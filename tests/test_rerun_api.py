from __future__ import annotations

from fastapi.testclient import TestClient

import app.api.routes.backtests as backtests_routes
from app.main import app


class FakeRuntime:
    def __init__(self) -> None:
        self.submissions: list[str] = []

    def submit(self, run_id: str) -> None:
        self.submissions.append(run_id)


def build_backtest_payload() -> dict:
    return {
        "spec_version": "backtest_spec.v1",
        "name": "pytest-rerun-demo",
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


def test_rerun_backtest_creates_new_queued_run_and_submits_to_runtime(monkeypatch):
    fake_runtime = FakeRuntime()
    monkeypatch.setattr(backtests_routes, "get_backtest_runtime", lambda: fake_runtime)

    with TestClient(app) as client:
        create_response = client.post("/api/v1/backtests", json=build_backtest_payload())
        assert create_response.status_code == 202
        original_payload = create_response.json()
        original_run_id = original_payload["run_id"]

        fake_runtime.submissions.clear()

        rerun_response = client.post(f"/api/v1/backtests/{original_run_id}/rerun")
        assert rerun_response.status_code == 202
        rerun_payload = rerun_response.json()

    assert rerun_payload["run_id"] != original_run_id
    assert rerun_payload["status"] == "queued"
    assert rerun_payload["name"] == original_payload["name"]
    assert rerun_payload["engine"] == original_payload["engine"]
    assert rerun_payload["spec_version"] == original_payload["spec_version"]
    assert rerun_payload["dataset_version"] == original_payload["dataset_version"]
    assert rerun_payload["requested_by"] == original_payload["requested_by"]
    assert rerun_payload["source_app"] == original_payload["source_app"]
    assert fake_runtime.submissions == [rerun_payload["run_id"]]


def test_rerun_backtest_returns_not_found_for_unknown_run(monkeypatch):
    fake_runtime = FakeRuntime()
    monkeypatch.setattr(backtests_routes, "get_backtest_runtime", lambda: fake_runtime)

    with TestClient(app) as client:
        response = client.post("/api/v1/backtests/btrun_missing/rerun")

    assert response.status_code == 404
    assert response.json() == {"detail": "Backtest run not found: btrun_missing"}
    assert fake_runtime.submissions == []
