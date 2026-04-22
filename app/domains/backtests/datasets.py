from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import json
import random

from app.domains.backtests.schemas import BacktestSpec, DailyBar


@dataclass(frozen=True)
class DatasetSnapshot:
    dataset_version: str
    symbol_bars: dict[str, list[DailyBar]]
    metadata: dict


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
    else:
        payload = {
            "source_type": spec.data.source_type,
            "timeframe": spec.data.timeframe,
            "bars_by_symbol": {
                symbol: [bar.model_dump(mode="json") for bar in bars]
                for symbol, bars in sorted((spec.data.bars_by_symbol or {}).items())
            },
        }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return f"dataset_{digest}"


def build_dataset_snapshot(spec: BacktestSpec) -> DatasetSnapshot:
    if spec.data.source_type == "synthetic_demo":
        symbol_bars = _build_synthetic_bars(spec)
    else:
        symbol_bars = _normalize_inline_bars(spec)
    metadata = {
        "source_type": spec.data.source_type,
        "timeframe": spec.data.timeframe,
        "symbol_count": len(symbol_bars),
        "row_count": sum(len(items) for items in symbol_bars.values()),
        "start_date": spec.data.start_date.isoformat(),
        "end_date": spec.data.end_date.isoformat(),
    }
    return DatasetSnapshot(
        dataset_version=preview_dataset_version(spec),
        symbol_bars=symbol_bars,
        metadata=metadata,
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
