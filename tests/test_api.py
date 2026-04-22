from __future__ import annotations

from time import sleep

from fastapi.testclient import TestClient

from app.main import app


def test_healthcheck():
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_create_backtest_run_and_fetch_results():
    payload = {
        "spec_version": "backtest_spec.v1",
        "name": "pytest-demo-run",
        "source": {"source_app": "pytest", "requested_by": "tests"},
        "universe": {"symbols": ["NVDA", "AAPL"]},
        "data": {
            "source_type": "synthetic_demo",
            "timeframe": "1D",
            "start_date": "2024-01-01",
            "end_date": "2024-06-30",
            "seed": 21,
        },
        "strategy": {
            "engine": "native_daily_ohlcv_replay",
            "side": "long",
            "entry_rule": {"kind": "breakout_high", "lookback_days": 20},
            "exit_rule": {
                "kind": "risk_or_time",
                "max_hold_days": 12,
                "stop_loss_pct": 0.05,
                "take_profit_pct": 0.1,
            },
        },
        "execution_model": {
            "initial_cash": 100000,
            "position_size_pct": 0.1,
            "commission_bps": 5,
            "slippage_bps": 2,
        },
        "validation_plan": {"split_mode": "date_ratio", "train_ratio": 0.7},
        "outputs": {"include_trades": True, "include_equity": True},
    }

    with TestClient(app) as client:
        response = client.post("/api/v1/backtests", json=payload)
        assert response.status_code == 202
        run_id = response.json()["run_id"]

        status_payload = None
        for _ in range(100):
            status_payload = client.get(f"/api/v1/backtests/{run_id}").json()
            if status_payload["status"] in {"completed", "failed", "cancelled"}:
                break
            sleep(0.05)

        assert status_payload is not None
        assert status_payload["status"] == "completed"
        assert status_payload["dataset_version"].startswith("dataset_")

        metrics = client.get(f"/api/v1/backtests/{run_id}/metrics")
        trades = client.get(f"/api/v1/backtests/{run_id}/trades")
        equity = client.get(f"/api/v1/backtests/{run_id}/equity")
        artifacts = client.get(f"/api/v1/backtests/{run_id}/artifacts")

        assert metrics.status_code == 200
        assert trades.status_code == 200
        assert equity.status_code == 200
        assert artifacts.status_code == 200
        assert metrics.json()["dataset_version"] == status_payload["dataset_version"]
        assert trades.json()["dataset_version"] == status_payload["dataset_version"]
        assert equity.json()["dataset_version"] == status_payload["dataset_version"]
        assert metrics.json()["split_summary"]["split_mode"] == "date_ratio"
        assert trades.json()["split_summary"]["split_mode"] == "date_ratio"
        assert equity.json()["split_summary"]["split_mode"] == "date_ratio"
        assert {item["scope"] for item in metrics.json()["items"]} == {"overall", "in_sample", "out_of_sample"}
        assert len(equity.json()["items"]) > 0
        assert len(artifacts.json()["items"]) >= 3
