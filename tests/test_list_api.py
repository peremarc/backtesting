from __future__ import annotations

from time import sleep

from fastapi.testclient import TestClient

import app.api.routes.backtests as backtests_routes
from app.main import app


class FakeRuntime:
    def submit(self, run_id: str) -> None:
        return None


def build_backtest_payload(*, seed: int, name: str) -> dict:
    return {
        "spec_version": "backtest_spec.v1",
        "name": name,
        "source": {"source_app": "pytest", "requested_by": "tests"},
        "universe": {"symbols": ["NVDA", "AAPL"]},
        "data": {
            "source_type": "synthetic_demo",
            "timeframe": "1D",
            "start_date": "2024-01-01",
            "end_date": "2024-06-30",
            "seed": seed,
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


def wait_for_completion(client: TestClient, run_id: str) -> None:
    for _ in range(100):
        payload = client.get(f"/api/v1/backtests/{run_id}").json()
        if payload["status"] in {"completed", "failed", "cancelled"}:
            break
        sleep(0.05)
    assert payload["status"] == "completed"


def test_list_backtest_runs_returns_stable_summary_items():
    fake_runtime = FakeRuntime()
    original_factory = backtests_routes.get_backtest_runtime
    backtests_routes.get_backtest_runtime = lambda: fake_runtime
    try:
        with TestClient(app) as client:
            queued_run = client.post(
                "/api/v1/backtests",
                json=build_backtest_payload(seed=51, name="list-queued"),
            ).json()
    finally:
        backtests_routes.get_backtest_runtime = original_factory

    with TestClient(app) as client:
        completed_run = client.post(
            "/api/v1/backtests",
            json=build_backtest_payload(seed=53, name="list-completed"),
        ).json()
        wait_for_completion(client, completed_run["run_id"])

        response = client.get("/api/v1/backtests")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) >= 2
    assert payload["items"][0]["submitted_at"] >= payload["items"][1]["submitted_at"]
    assert {item["run_id"] for item in payload["items"]} >= {queued_run["run_id"], completed_run["run_id"]}


def test_list_backtest_runs_supports_status_and_engine_filters():
    fake_runtime = FakeRuntime()
    original_factory = backtests_routes.get_backtest_runtime
    backtests_routes.get_backtest_runtime = lambda: fake_runtime
    try:
        with TestClient(app) as client:
            queued_run = client.post(
                "/api/v1/backtests",
                json=build_backtest_payload(seed=61, name="filter-queued"),
            ).json()
    finally:
        backtests_routes.get_backtest_runtime = original_factory

    with TestClient(app) as client:
        completed_run = client.post(
            "/api/v1/backtests",
            json=build_backtest_payload(seed=63, name="filter-completed"),
        ).json()
        wait_for_completion(client, completed_run["run_id"])

        response = client.get(
            "/api/v1/backtests",
            params={"status_filter": "completed", "engine": "native_daily_ohlcv_replay"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert any(item["run_id"] == completed_run["run_id"] for item in payload["items"])
    assert all(item["status"] == "completed" for item in payload["items"])
    assert all(item["engine"] == "native_daily_ohlcv_replay" for item in payload["items"])
    assert all(item["run_id"] != queued_run["run_id"] for item in payload["items"])
