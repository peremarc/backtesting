from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from time import sleep

from fastapi.testclient import TestClient

import app.domains.backtests.datasets as datasets
from app.main import app


def build_yahoo_payload() -> dict:
    return {
        "spec_version": "backtest_spec.v1",
        "name": "yahoo-aapl-ma-cross",
        "source": {"source_app": "pytest", "requested_by": "tests"},
        "universe": {"symbols": ["AAPL"]},
        "data": {
            "source_type": "yahoo_chart",
            "timeframe": "1D",
            "start_date": "2024-01-01",
            "end_date": "2024-04-30",
        },
        "strategy": {
            "engine": "native_daily_ohlcv_replay",
            "side": "long",
            "entry_rule": {
                "kind": "moving_average_cross",
                "fast_window": 5,
                "slow_window": 10,
            },
            "exit_rule": {
                "kind": "moving_average_crossunder",
            },
        },
        "execution_model": {
            "initial_cash": 100000,
            "position_size_pct": 0.5,
            "commission_bps": 0,
            "slippage_bps": 0,
        },
        "validation_plan": {"split_mode": "date_ratio", "train_ratio": 0.7},
        "outputs": {"include_trades": True, "include_equity": True},
    }


def wait_for_completion(client: TestClient, run_id: str) -> dict:
    payload = None
    for _ in range(120):
        payload = client.get(f"/api/v1/backtests/{run_id}").json()
        if payload["status"] in {"completed", "failed", "cancelled"}:
            break
        sleep(0.05)
    assert payload is not None
    assert payload["status"] == "completed"
    return payload


def fake_yahoo_payload(symbol: str, *, start_date: date, end_date: date, interval: str) -> dict:
    del symbol, start_date, end_date, interval
    business_dates = _business_days(date(2024, 1, 2), 80)
    closes = (
        [100.0] * 15
        + [101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0, 108.0, 109.0, 110.0]
        + [111.0] * 15
        + [110.0, 109.0, 108.0, 107.0, 106.0, 105.0, 104.0, 103.0, 102.0, 101.0]
        + [100.0] * 30
    )
    timestamps = [
        int(datetime.combine(trade_date, datetime.min.time(), tzinfo=UTC).timestamp())
        for trade_date in business_dates
    ]
    opens = [close - 0.4 for close in closes]
    highs = [close + 0.6 for close in closes]
    lows = [close - 0.8 for close in closes]
    volumes = [1_000_000 + index * 1000 for index, _ in enumerate(closes)]
    return {
        "chart": {
            "result": [
                {
                    "meta": {
                        "currency": "USD",
                        "symbol": "AAPL",
                        "dataGranularity": "1d",
                        "range": "custom",
                    },
                    "timestamp": timestamps,
                    "indicators": {
                        "quote": [
                            {
                                "open": opens,
                                "high": highs,
                                "low": lows,
                                "close": closes,
                                "volume": volumes,
                            }
                        ]
                    },
                }
            ],
            "error": None,
        }
    }


def _business_days(start_date: date, count: int) -> list[date]:
    items: list[date] = []
    cursor = start_date
    while len(items) < count:
        if cursor.weekday() < 5:
            items.append(cursor)
        cursor += timedelta(days=1)
    return items


def test_create_yahoo_chart_moving_average_backtest(monkeypatch):
    monkeypatch.setattr(datasets, "_fetch_yahoo_chart_payload", fake_yahoo_payload)

    with TestClient(app) as client:
        create_response = client.post("/api/v1/backtests", json=build_yahoo_payload())
        assert create_response.status_code == 202
        run_id = create_response.json()["run_id"]

        status_payload = wait_for_completion(client, run_id)
        metrics = client.get(f"/api/v1/backtests/{run_id}/metrics")
        trades = client.get(f"/api/v1/backtests/{run_id}/trades")
        artifacts = client.get(f"/api/v1/backtests/{run_id}/artifacts")

    assert status_payload["dataset_version"].startswith("dataset_")
    assert metrics.status_code == 200
    assert trades.status_code == 200
    assert artifacts.status_code == 200

    metrics_payload = metrics.json()
    trades_payload = trades.json()
    artifacts_payload = artifacts.json()

    assert metrics_payload["dataset_version"] == status_payload["dataset_version"]
    assert metrics_payload["split_summary"]["split_mode"] == "date_ratio"
    assert metrics_payload["items"][0]["payload"]["dataset_version"] == status_payload["dataset_version"]
    assert len(trades_payload["items"]) >= 1
    assert {item["exit_reason"] for item in trades_payload["items"]} >= {"moving_average_crossunder"}

    dataset_artifact = next(
        item for item in artifacts_payload["items"] if item["artifact_type"] == "dataset_snapshot"
    )
    assert dataset_artifact["payload"]["metadata"]["source_type"] == "yahoo_chart"
    assert dataset_artifact["payload"]["source_details"]["provider"] == "yahoo_chart"
    assert dataset_artifact["payload"]["split_summary"]["scopes"]["overall"]["symbol_count"] == 1
