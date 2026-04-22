from __future__ import annotations

from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.domains.backtests.schemas import BacktestSpec


def _bar(trade_date: str, *, close: float = 101.0) -> dict[str, object]:
    return {
        "date": trade_date,
        "open": close - 1.0,
        "high": close + 1.0,
        "low": close - 2.0,
        "close": close,
        "volume": 1_000_000,
    }


def _inline_payload() -> dict[str, object]:
    return {
        "spec_version": "backtest_spec.v1",
        "name": "inline-bars-spec",
        "universe": {"symbols": ["AAPL"]},
        "data": {
            "source_type": "inline_bars",
            "timeframe": "1D",
            "start_date": "2024-01-01",
            "end_date": "2024-01-31",
            "bars_by_symbol": {
                "AAPL": [
                    _bar("2024-01-02", close=101.0),
                    _bar("2024-01-03", close=102.0),
                ]
            },
        },
    }


def _assert_single_error(
    exc_info: pytest.ExceptionInfo[ValidationError],
    *,
    message: str,
    loc: tuple[str, ...] | None = None,
) -> None:
    errors = exc_info.value.errors(include_url=False)
    assert len(errors) == 1
    if loc is not None:
        assert errors[0]["loc"] == loc
    assert errors[0]["msg"] == f"Value error, {message}"


@pytest.mark.parametrize(
    ("symbols", "message"),
    [
        (["AAPL", " "], "symbols must not contain blank entries"),
        (["aapl", " AAPL "], "symbols contains duplicate entries: AAPL"),
    ],
)
def test_backtest_spec_rejects_invalid_universe_symbols(symbols: list[str], message: str):
    payload = _inline_payload()
    payload["universe"] = {"symbols": symbols}

    with pytest.raises(ValidationError) as exc_info:
        BacktestSpec.model_validate(payload)

    _assert_single_error(exc_info, loc=("universe", "symbols"), message=message)


def test_backtest_spec_rejects_duplicate_inline_bar_symbols_after_normalization():
    payload = _inline_payload()
    payload["data"]["bars_by_symbol"] = {
        "aapl": [_bar("2024-01-02", close=101.0)],
        " AAPL ": [_bar("2024-01-03", close=102.0)],
    }

    with pytest.raises(ValidationError) as exc_info:
        BacktestSpec.model_validate(payload)

    _assert_single_error(
        exc_info,
        loc=("data", "bars_by_symbol"),
        message="bars_by_symbol contains duplicate symbols: AAPL",
    )


def test_backtest_spec_rejects_duplicate_trading_dates_per_symbol():
    payload = _inline_payload()
    payload["data"]["bars_by_symbol"] = {
        "AAPL": [
            _bar("2024-01-02", close=101.0),
            _bar("2024-01-02", close=102.0),
        ]
    }

    with pytest.raises(ValidationError) as exc_info:
        BacktestSpec.model_validate(payload)

    _assert_single_error(
        exc_info,
        loc=("data",),
        message="inline_bars contains duplicate trading dates: AAPL=2024-01-02",
    )


def test_backtest_spec_rejects_inline_bars_outside_requested_range():
    payload = _inline_payload()
    payload["data"]["bars_by_symbol"] = {
        "AAPL": [
            _bar("2023-12-29", close=99.0),
            _bar("2024-01-02", close=101.0),
        ]
    }

    with pytest.raises(ValidationError) as exc_info:
        BacktestSpec.model_validate(payload)

    _assert_single_error(
        exc_info,
        loc=("data",),
        message="inline_bars contains bars outside 2024-01-01..2024-01-31: AAPL=2023-12-29",
    )


def test_backtest_spec_rejects_missing_inline_bar_coverage_for_universe():
    payload = deepcopy(_inline_payload())
    payload["universe"] = {"symbols": ["AAPL", "MSFT"]}

    with pytest.raises(ValidationError) as exc_info:
        BacktestSpec.model_validate(payload)

    _assert_single_error(
        exc_info,
        loc=(),
        message="bars_by_symbol is missing symbols: MSFT",
    )
