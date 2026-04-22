from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_capabilities_exposes_discovery_and_lifecycle_contract():
    with TestClient(app) as client:
        response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    payload = response.json()
    assert payload["discovery"]["docs"] == "/docs"
    assert payload["discovery"]["ai_context"] == "/ai/context"
    assert payload["run_statuses"] == [
        "queued",
        "running",
        "cancel_requested",
        "completed",
        "failed",
        "cancelled",
    ]
    assert payload["terminal_run_statuses"] == ["completed", "failed", "cancelled"]
    assert payload["artifact_types"] == ["dataset_snapshot", "metrics", "trades", "equity"]
    assert {item["template_id"] for item in payload["supported_strategy_templates"]} == {
        "breakout_risk_or_time",
        "moving_average_cross_daily",
    }


def test_ai_context_uses_forwarded_public_base_url_and_lists_key_examples():
    headers = {
        "host": "dev-backtesting.peremarc.com",
        "x-forwarded-proto": "https",
        "x-forwarded-host": "dev-backtesting.peremarc.com",
    }

    with TestClient(app) as client:
        response = client.get("/ai/context", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["base_url"] == "https://dev-backtesting.peremarc.com"
    assert payload["endpoint_urls"]["create_run"] == "https://dev-backtesting.peremarc.com/api/v1/backtests"
    assert payload["contract"]["supported_timeframes"] == ["1D"]
    assert payload["minimal_backtest_request"]["data"]["source_type"] == "yahoo_chart"
    assert payload["minimal_backtest_request"]["strategy"]["entry_rule"]["kind"] == "moving_average_cross"
    assert payload["minimal_compare_request"]["headline_metric"] == "total_return_pct"
    assert "trading-research-app" in payload["assistant_prompt"]


def test_ai_context_text_alias_returns_plain_text_prompt():
    with TestClient(app) as client:
        response = client.get("/ai/help?format=text")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "Backtesting Service AI Context" in response.text
    assert "POST /api/v1/backtests" in response.text
    assert "terminal_run_statuses" in response.text
