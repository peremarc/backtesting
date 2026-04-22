from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_root_redirects_browser_requests_to_playground():
    with TestClient(app) as client:
        response = client.get("/", headers={"accept": "text/html"}, follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "/playground"


def test_root_keeps_json_metadata_for_non_html_clients():
    with TestClient(app) as client:
        response = client.get("/", headers={"accept": "application/json"})

    assert response.status_code == 200
    assert response.json()["playground"] == "/playground"
    assert response.json()["ai_context"] == "/ai/context"
    assert response.json()["openapi"] == "/openapi.json"


def test_playground_page_renders_html_shell():
    with TestClient(app) as client:
        response = client.get("/playground")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    assert "Simple backtesting for a real ticker and a real date range." in body
    assert "Ticker" in body
    assert "Fast moving average" in body
    assert "Run backtest" in body
    assert "Moving average crossover on" in body
    assert "/api/v1" in body
    assert "/ai/context" in body
    assert "OpenAPI Docs" in body
