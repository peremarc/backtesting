from __future__ import annotations

from time import sleep

from fastapi.testclient import TestClient

from app.main import app


def build_backtest_payload() -> dict:
    return {
        "spec_version": "backtest_spec.v1",
        "name": "dataset-artifact-run",
        "source": {"source_app": "pytest", "requested_by": "tests"},
        "universe": {"symbols": ["NVDA", "AAPL"]},
        "data": {
            "source_type": "synthetic_demo",
            "timeframe": "1D",
            "start_date": "2024-01-01",
            "end_date": "2024-06-30",
            "seed": 17,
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


def test_completed_run_exposes_dataset_snapshot_artifact():
    with TestClient(app) as client:
        create_response = client.post("/api/v1/backtests", json=build_backtest_payload())
        assert create_response.status_code == 202
        run_payload = create_response.json()
        run_id = run_payload["run_id"]

        status_payload = None
        for _ in range(100):
            status_payload = client.get(f"/api/v1/backtests/{run_id}").json()
            if status_payload["status"] in {"completed", "failed", "cancelled"}:
                break
            sleep(0.05)

        assert status_payload is not None
        assert status_payload["status"] == "completed"

        artifacts_response = client.get(f"/api/v1/backtests/{run_id}/artifacts")
        assert artifacts_response.status_code == 200
        artifacts_payload = artifacts_response.json()

    dataset_artifact = next(
        item for item in artifacts_payload["items"] if item["artifact_type"] == "dataset_snapshot"
    )
    assert dataset_artifact["content_type"] == "application/json"
    assert dataset_artifact["file_path"].endswith("/dataset_snapshot.json")
    assert dataset_artifact["payload"]["run_id"] == run_id
    assert dataset_artifact["payload"]["dataset_version"] == status_payload["dataset_version"]
    assert dataset_artifact["payload"]["metadata"] == {
        "source_type": "synthetic_demo",
        "timeframe": "1D",
        "symbol_count": 2,
        "row_count": 260,
        "start_date": "2024-01-01",
        "end_date": "2024-06-30",
    }
