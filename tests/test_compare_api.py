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


def wait_for_completion(client: TestClient, run_id: str) -> dict:
    status_payload = None
    for _ in range(100):
        status_payload = client.get(f"/api/v1/backtests/{run_id}").json()
        if status_payload["status"] in {"completed", "failed", "cancelled"}:
            break
        sleep(0.05)
    assert status_payload is not None
    assert status_payload["status"] == "completed"
    return status_payload


def test_compare_completed_runs_orders_by_total_return_pct():
    with TestClient(app) as client:
        run_a = client.post("/api/v1/backtests", json=build_backtest_payload(seed=17, name="compare-a")).json()
        run_b = client.post("/api/v1/backtests", json=build_backtest_payload(seed=29, name="compare-b")).json()

        completed_a = wait_for_completion(client, run_a["run_id"])
        completed_b = wait_for_completion(client, run_b["run_id"])

        response = client.post(
            "/api/v1/backtests/compare",
            json={"run_ids": [completed_a["run_id"], completed_b["run_id"]]},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["headline_metric"] == "total_return_pct"
    assert len(payload["items"]) == 2
    assert payload["ordered_run_ids"] == [item["run_id"] for item in payload["items"]]
    assert all(item["status"] == "completed" for item in payload["items"])
    assert all({scope["scope"] for scope in item["scopes"]} == {"overall", "in_sample", "out_of_sample"} for item in payload["items"])
    assert all(item["split_summary"]["split_mode"] == "date_ratio" for item in payload["items"])

    headline_values = [item["headline_value"] for item in payload["items"]]
    assert headline_values == sorted(headline_values, reverse=True)


def test_compare_returns_not_found_for_unknown_run():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/backtests/compare",
            json={"run_ids": ["btrun_missing_a", "btrun_missing_b"]},
        )

    assert response.status_code == 404
    assert response.json() == {"detail": "Backtest runs not found: btrun_missing_a, btrun_missing_b"}


def test_compare_rejects_non_completed_runs(monkeypatch):
    fake_runtime = FakeRuntime()
    monkeypatch.setattr(backtests_routes, "get_backtest_runtime", lambda: fake_runtime)

    with TestClient(app) as client:
        queued_run = client.post(
            "/api/v1/backtests",
            json=build_backtest_payload(seed=41, name="compare-queued"),
        ).json()

    monkeypatch.undo()

    with TestClient(app) as client:
        completed_run = client.post(
            "/api/v1/backtests",
            json=build_backtest_payload(seed=43, name="compare-completed"),
        ).json()
        wait_for_completion(client, completed_run["run_id"])

        response = client.post(
            "/api/v1/backtests/compare",
            json={"run_ids": [completed_run["run_id"], queued_run["run_id"]]},
        )

    assert response.status_code == 409
    assert response.json() == {"detail": f"Backtest run is not completed: {queued_run['run_id']}"}
