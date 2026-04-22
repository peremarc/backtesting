from __future__ import annotations

from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient

import app.domains.backtests.service as backtest_service
from app.main import app


def build_backtest_payload() -> dict:
    return {
        "spec_version": "backtest_spec.v1",
        "name": "cancel-running-run",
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


def wait_for_status(client: TestClient, run_id: str, *, expected: set[str], timeout_seconds: float = 2.0) -> dict:
    deadline = monotonic() + timeout_seconds
    payload = None
    while monotonic() < deadline:
        payload = client.get(f"/api/v1/backtests/{run_id}").json()
        if payload["status"] in expected:
            return payload
        sleep(0.02)
    raise AssertionError(f"run {run_id} did not reach one of {sorted(expected)}; last payload={payload}")


def test_cancel_running_backtest_transitions_to_cancelled(monkeypatch):
    started = Event()

    def slow_cancellable_run(spec, *, cancel_requested):
        del spec
        started.set()
        deadline = monotonic() + 3.0
        while monotonic() < deadline:
            if cancel_requested():
                raise backtest_service.RunCancelled("Backtest run cancelled by user.")
            sleep(0.02)
        raise AssertionError("test backtest did not observe cancellation in time")

    monkeypatch.setattr(backtest_service, "run_backtest_spec", slow_cancellable_run)

    with TestClient(app) as client:
        create_response = client.post("/api/v1/backtests", json=build_backtest_payload())
        assert create_response.status_code == 202
        run_id = create_response.json()["run_id"]

        assert started.wait(timeout=1.0)
        running_payload = wait_for_status(client, run_id, expected={"running"})
        assert running_payload["status"] == "running"

        cancel_response = client.post(f"/api/v1/backtests/{run_id}/cancel")
        assert cancel_response.status_code == 200
        assert cancel_response.json()["status"] in {"cancel_requested", "cancelled"}

        cancelled_payload = wait_for_status(client, run_id, expected={"cancelled"})

    assert cancelled_payload["status"] == "cancelled"
