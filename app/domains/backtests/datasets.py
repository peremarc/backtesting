from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
import hashlib
import json
import random
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.domains.backtests.schemas import BacktestSpec, DailyBar

YAHOO_CHART_BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart"


@dataclass(frozen=True)
class DatasetSnapshot:
    dataset_version: str
    symbol_bars: dict[str, list[DailyBar]]
    metadata: dict
    source_details: dict
    symbol_summaries: dict[str, dict]


def preview_dataset_version(spec: BacktestSpec) -> str:
    if spec.data.source_type == "synthetic_demo":
        payload = {
            "source_type": spec.data.source_type,
            "start_date": spec.data.start_date.isoformat(),
            "end_date": spec.data.end_date.isoformat(),
            "timeframe": spec.data.timeframe,
            "symbols": spec.universe.symbols,
            "seed": spec.data.seed,
        }
    elif spec.data.source_type == "inline_bars":
        payload = {
            "source_type": spec.data.source_type,
            "timeframe": spec.data.timeframe,
            "bars_by_symbol": {
                symbol: [bar.model_dump(mode="json") for bar in bars]
                for symbol, bars in sorted((spec.data.bars_by_symbol or {}).items())
            },
        }
    else:
        payload = {
            "source_type": spec.data.source_type,
            "timeframe": spec.data.timeframe,
            "symbols": spec.universe.symbols,
            "start_date": spec.data.start_date.isoformat(),
            "end_date": spec.data.end_date.isoformat(),
        }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return f"dataset_{digest}"


def build_dataset_snapshot(spec: BacktestSpec) -> DatasetSnapshot:
    if spec.data.source_type == "synthetic_demo":
        symbol_bars = _build_synthetic_bars(spec)
    elif spec.data.source_type == "inline_bars":
        symbol_bars = _normalize_inline_bars(spec)
    else:
        symbol_bars = _build_yahoo_chart_bars(spec)
    source_details = _build_source_details(spec)
    symbol_summaries = _build_symbol_summaries(symbol_bars)
    metadata = {
        "source_type": spec.data.source_type,
        "timeframe": spec.data.timeframe,
        "symbol_count": len(symbol_bars),
        "row_count": sum(len(items) for items in symbol_bars.values()),
        "start_date": spec.data.start_date.isoformat(),
        "end_date": spec.data.end_date.isoformat(),
    }
    dataset_version = preview_dataset_version(spec)
    if spec.data.source_type == "yahoo_chart":
        dataset_version = _materialized_dataset_version(
            spec,
            metadata=metadata,
            symbol_summaries=symbol_summaries,
        )
    return DatasetSnapshot(
        dataset_version=dataset_version,
        symbol_bars=symbol_bars,
        metadata=metadata,
        source_details=source_details,
        symbol_summaries=symbol_summaries,
    )


def _business_days(start_date: date, end_date: date) -> list[date]:
    cursor = start_date
    values: list[date] = []
    while cursor <= end_date:
        if cursor.weekday() < 5:
            values.append(cursor)
        cursor += timedelta(days=1)
    return values


def _symbol_seed(base_seed: int, symbol: str) -> int:
    return base_seed + sum((index + 1) * ord(char) for index, char in enumerate(symbol))


def _build_synthetic_bars(spec: BacktestSpec) -> dict[str, list[DailyBar]]:
    dates = _business_days(spec.data.start_date, spec.data.end_date)
    symbol_bars: dict[str, list[DailyBar]] = {}
    for symbol in spec.universe.symbols:
        rng = random.Random(_symbol_seed(spec.data.seed, symbol))
        previous_close = 70.0 + rng.random() * 80.0
        bars: list[DailyBar] = []
        for index, current_date in enumerate(dates):
            drift = 0.0008 + rng.random() * 0.0015
            if index % 17 == 0:
                drift += 0.02
            noise = rng.gauss(0.0, 0.012)
            gap = rng.gauss(0.0, 0.004)
            open_price = max(previous_close * (1 + gap), 1.0)
            close_price = max(open_price * (1 + drift + noise), 1.0)
            intraday = abs(rng.gauss(0.014, 0.006)) + 0.004
            high_price = max(open_price, close_price) * (1 + intraday)
            low_price = max(min(open_price, close_price) * (1 - intraday), 0.5)
            volume = int(800_000 + rng.random() * 2_200_000)
            bars.append(
                DailyBar(
                    date=current_date,
                    open=round(open_price, 4),
                    high=round(high_price, 4),
                    low=round(low_price, 4),
                    close=round(close_price, 4),
                    volume=volume,
                )
            )
            previous_close = close_price
        symbol_bars[symbol] = bars
    return symbol_bars


def _normalize_inline_bars(spec: BacktestSpec) -> dict[str, list[DailyBar]]:
    symbol_bars: dict[str, list[DailyBar]] = {}
    for symbol in spec.universe.symbols:
        items = list(spec.data.bars_by_symbol.get(symbol, [])) if spec.data.bars_by_symbol else []
        filtered = [
            bar
            for bar in sorted(items, key=lambda item: item.date)
            if spec.data.start_date <= bar.date <= spec.data.end_date
        ]
        if not filtered:
            raise ValueError(f"Inline bars for {symbol} are empty inside the requested date range.")
        symbol_bars[symbol] = filtered
    return symbol_bars


def _build_source_details(spec: BacktestSpec) -> dict:
    details = {
        "source_type": spec.data.source_type,
        "timeframe": spec.data.timeframe,
        "start_date": spec.data.start_date.isoformat(),
        "end_date": spec.data.end_date.isoformat(),
    }
    if spec.data.source_type == "synthetic_demo":
        details["seed"] = spec.data.seed
    elif spec.data.source_type == "yahoo_chart":
        details["provider"] = "yahoo_chart"
        details["request_symbols"] = list(spec.universe.symbols)
    else:
        details["inline_symbol_count"] = len(spec.data.bars_by_symbol or {})
    return details


def _build_symbol_summaries(symbol_bars: dict[str, list[DailyBar]]) -> dict[str, dict]:
    summaries: dict[str, dict] = {}
    for symbol, bars in sorted(symbol_bars.items()):
        serialized = [bar.model_dump(mode="json") for bar in bars]
        digest = hashlib.sha256(json.dumps(serialized, sort_keys=True).encode("utf-8")).hexdigest()[:16]
        first_bar = bars[0] if bars else None
        last_bar = bars[-1] if bars else None
        summaries[symbol] = {
            "bar_count": len(bars),
            "start_date": first_bar.date.isoformat() if first_bar else None,
            "end_date": last_bar.date.isoformat() if last_bar else None,
            "bars_digest": digest,
        }
    return summaries


def _build_yahoo_chart_bars(spec: BacktestSpec) -> dict[str, list[DailyBar]]:
    symbol_bars: dict[str, list[DailyBar]] = {}
    for symbol in spec.universe.symbols:
        payload = _fetch_yahoo_chart_payload(
            symbol,
            start_date=spec.data.start_date,
            end_date=spec.data.end_date,
            interval="1d",
        )
        rows = _extract_yahoo_daily_bars(
            payload,
            start_date=spec.data.start_date,
            end_date=spec.data.end_date,
        )
        if not rows:
            raise ValueError(f"Yahoo chart source returned no bars for {symbol} in the requested date range.")
        symbol_bars[symbol] = rows
    return symbol_bars


def _fetch_yahoo_chart_payload(symbol: str, *, start_date: date, end_date: date, interval: str) -> dict:
    period1 = int(datetime.combine(start_date, time.min, tzinfo=UTC).timestamp())
    period2 = int(datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC).timestamp())
    params = urlencode(
        {
            "interval": interval,
            "period1": str(period1),
            "period2": str(period2),
            "includePrePost": "false",
            "events": "div,splits",
        }
    )
    url = f"{YAHOO_CHART_BASE_URL}/{symbol}?{params}"
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def _extract_yahoo_daily_bars(payload: dict, *, start_date: date, end_date: date) -> list[DailyBar]:
    chart = payload.get("chart") or {}
    error = chart.get("error")
    if error:
        raise ValueError(f"Yahoo chart source returned an error: {error}")
    results = chart.get("result") or []
    if not results:
        raise ValueError("Yahoo chart source returned no result set.")
    result = results[0]
    timestamps = result.get("timestamp") or []
    indicators = (result.get("indicators") or {}).get("quote") or []
    if not indicators:
        raise ValueError("Yahoo chart source returned no quote indicators.")
    quote = indicators[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []
    limit = min(len(timestamps), len(opens), len(highs), len(lows), len(closes), len(volumes))
    rows: list[DailyBar] = []
    for index in range(limit):
        open_price = opens[index]
        high_price = highs[index]
        low_price = lows[index]
        close_price = closes[index]
        if None in {open_price, high_price, low_price, close_price}:
            continue
        trade_date = datetime.fromtimestamp(int(timestamps[index]), UTC).date()
        if not start_date <= trade_date <= end_date:
            continue
        rows.append(
            DailyBar(
                date=trade_date,
                open=round(float(open_price), 4),
                high=round(float(high_price), 4),
                low=round(float(low_price), 4),
                close=round(float(close_price), 4),
                volume=max(int(volumes[index] or 0), 0),
            )
        )
    return rows


def _materialized_dataset_version(
    spec: BacktestSpec,
    *,
    metadata: dict,
    symbol_summaries: dict[str, dict],
) -> str:
    payload = {
        "source_type": spec.data.source_type,
        "timeframe": spec.data.timeframe,
        "metadata": metadata,
        "symbol_summaries": symbol_summaries,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return f"dataset_{digest}"
