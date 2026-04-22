from __future__ import annotations

import json
from typing import Any

from app.core.config import Settings
from app.domains.backtests.schemas import AIContextRead

SUPPORTED_DATA_SOURCES = ["synthetic_demo", "inline_bars", "yahoo_chart"]
SUPPORTED_TIMEFRAMES = ["1D"]
SUPPORTED_ENTRY_RULES = ["breakout_high", "moving_average_cross"]
SUPPORTED_EXIT_RULES = ["risk_or_time", "moving_average_crossunder"]
SUPPORTED_VALIDATION_MODES = ["date_ratio"]
RUN_STATUSES = ["queued", "running", "cancel_requested", "completed", "failed", "cancelled"]
TERMINAL_RUN_STATUSES = ["completed", "failed", "cancelled"]
RESULT_SCOPES = ["overall", "in_sample", "out_of_sample"]
ARTIFACT_TYPES = ["dataset_snapshot", "metrics", "trades", "equity"]

SUPPORTED_STRATEGY_TEMPLATES = [
    {
        "template_id": "breakout_risk_or_time",
        "name": "Daily breakout with risk and max-hold exit",
        "description": (
            "Long-only breakout on daily highs with stop loss, take profit, and maximum holding period."
        ),
        "entry_rule_kind": "breakout_high",
        "exit_rule_kind": "risk_or_time",
    },
    {
        "template_id": "moving_average_cross_daily",
        "name": "Daily moving average crossover",
        "description": (
            "Long-only daily moving average crossover entry with moving average crossunder exit."
        ),
        "entry_rule_kind": "moving_average_cross",
        "exit_rule_kind": "moving_average_crossunder",
    },
]

DATA_SOURCE_DETAILS = [
    {
        "source_type": "synthetic_demo",
        "description": "Deterministic built-in dataset for smoke tests and contract validation.",
        "notes": [
            "Good default when an agent wants to validate API wiring before using market data.",
            "dataset_version is deterministic from the requested date range and seed.",
        ],
    },
    {
        "source_type": "inline_bars",
        "description": "Client-supplied frozen daily OHLCV bars by symbol.",
        "notes": [
            "The request must include data.bars_by_symbol for every symbol in universe.symbols.",
            "Use this when the caller already materialized a dataset and wants a fully frozen replay.",
        ],
    },
    {
        "source_type": "yahoo_chart",
        "description": "Daily OHLCV bars downloaded from Yahoo Finance chart API at run time.",
        "notes": [
            "Best fit for quick research on a real ticker such as AAPL without managing a local dataset.",
            "External provider behavior can change or rate limit; dataset_version is materialized from returned bars.",
        ],
    },
]


def normalize_base_url(base_url: str) -> str:
    return base_url.rstrip("/")


def build_discovery_paths(api_prefix: str) -> dict[str, str]:
    return {
        "root": "/",
        "playground": "/playground",
        "docs": "/docs",
        "redoc": "/redoc",
        "openapi": "/openapi.json",
        "health": f"{api_prefix}/health",
        "capabilities": f"{api_prefix}/capabilities",
        "ai_context": "/ai/context",
        "ai_help": "/ai/help",
    }


def build_endpoint_catalog(settings: Settings) -> dict[str, str]:
    api_prefix = settings.api_prefix
    catalog = build_discovery_paths(api_prefix)
    catalog.update(
        {
            "create_run": f"{api_prefix}/backtests",
            "list_runs": f"{api_prefix}/backtests",
            "get_run": f"{api_prefix}/backtests/{{run_id}}",
            "get_metrics": f"{api_prefix}/backtests/{{run_id}}/metrics",
            "get_trades": f"{api_prefix}/backtests/{{run_id}}/trades",
            "get_equity": f"{api_prefix}/backtests/{{run_id}}/equity",
            "list_artifacts": f"{api_prefix}/backtests/{{run_id}}/artifacts",
            "download_artifact": f"{api_prefix}/backtests/{{run_id}}/artifacts/{{artifact_type}}",
            "cancel_run": f"{api_prefix}/backtests/{{run_id}}/cancel",
            "rerun": f"{api_prefix}/backtests/{{run_id}}/rerun",
            "compare_runs": f"{api_prefix}/backtests/compare",
        }
    )
    return catalog


def build_endpoint_urls(base_url: str, endpoints: dict[str, str]) -> dict[str, str]:
    normalized_base_url = normalize_base_url(base_url)
    return {
        name: f"{normalized_base_url}{path}"
        for name, path in endpoints.items()
    }


def build_contract(settings: Settings) -> dict[str, Any]:
    return {
        "spec_version": "backtest_spec.v1",
        "engines": [settings.default_engine],
        "supported_data_sources": list(SUPPORTED_DATA_SOURCES),
        "supported_timeframes": list(SUPPORTED_TIMEFRAMES),
        "supported_entry_rules": list(SUPPORTED_ENTRY_RULES),
        "supported_exit_rules": list(SUPPORTED_EXIT_RULES),
        "supported_strategy_templates": list(SUPPORTED_STRATEGY_TEMPLATES),
        "validation_modes": list(SUPPORTED_VALIDATION_MODES),
        "run_statuses": list(RUN_STATUSES),
        "terminal_run_statuses": list(TERMINAL_RUN_STATUSES),
        "result_scopes": list(RESULT_SCOPES),
        "artifact_types": list(ARTIFACT_TYPES),
    }


def build_minimal_backtest_request() -> dict[str, Any]:
    return {
        "spec_version": "backtest_spec.v1",
        "name": "aapl-daily-ma-cross",
        "source": {
            "source_app": "trading-research-app",
            "requested_by": "strategy-hypothesis-agent",
        },
        "target": {
            "hypothesis_code": "ma_cross_aapl_daily_v1",
        },
        "universe": {
            "symbols": ["AAPL"],
        },
        "data": {
            "source_type": "yahoo_chart",
            "timeframe": "1D",
            "start_date": "2025-04-22",
            "end_date": "2026-04-22",
        },
        "strategy": {
            "engine": "native_daily_ohlcv_replay",
            "side": "long",
            "entry_rule": {
                "kind": "moving_average_cross",
                "fast_window": 20,
                "slow_window": 50,
            },
            "exit_rule": {
                "kind": "moving_average_crossunder",
            },
        },
        "execution_model": {
            "initial_cash": 100000,
            "position_size_pct": 0.25,
            "commission_bps": 5,
            "slippage_bps": 2,
        },
        "validation_plan": {
            "split_mode": "date_ratio",
            "train_ratio": 0.7,
        },
        "outputs": {
            "include_trades": True,
            "include_equity": True,
        },
        "metadata": {
            "thesis": "Test whether a simple daily MA crossover on AAPL has positive out-of-sample expectancy.",
        },
    }


def build_breakout_backtest_request() -> dict[str, Any]:
    return {
        "spec_version": "backtest_spec.v1",
        "name": "nvda-breakout-smoke",
        "source": {
            "source_app": "trading-research-app",
            "requested_by": "strategy-hypothesis-agent",
        },
        "universe": {
            "symbols": ["NVDA"],
        },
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
            "entry_rule": {
                "kind": "breakout_high",
                "lookback_days": 20,
            },
            "exit_rule": {
                "kind": "risk_or_time",
                "max_hold_days": 12,
                "stop_loss_pct": 0.05,
                "take_profit_pct": 0.10,
            },
        },
        "execution_model": {
            "initial_cash": 100000,
            "position_size_pct": 0.10,
            "commission_bps": 5,
            "slippage_bps": 2,
        },
        "validation_plan": {
            "split_mode": "date_ratio",
            "train_ratio": 0.7,
        },
        "outputs": {
            "include_trades": True,
            "include_equity": True,
        },
    }


def build_minimal_compare_request() -> dict[str, Any]:
    return {
        "run_ids": ["btrun_first", "btrun_second"],
        "headline_metric": "total_return_pct",
    }


def build_ai_context(settings: Settings, base_url: str) -> AIContextRead:
    endpoints = build_endpoint_catalog(settings)
    payload: dict[str, Any] = {
        "service": settings.app_name,
        "version": settings.app_version,
        "base_url": normalize_base_url(base_url),
        "purpose": (
            "Run reproducible daily OHLCV backtests through a simple API that can be consumed by "
            "internal research bots and operator-facing tools."
        ),
        "intended_consumer": (
            "AI assistants and internal apps such as trading-research-app that need to discover "
            "how to submit backtests, inspect results, and compare hypotheses."
        ),
        "discovery": build_discovery_paths(settings.api_prefix),
        "endpoints": endpoints,
        "endpoint_urls": build_endpoint_urls(base_url, endpoints),
        "recommended_workflow": [
            "Call GET /api/v1/capabilities first for a compact machine-readable contract.",
            "Call GET /ai/context when an assistant needs a richer integration guide or a pasteable text prompt.",
            "Use GET /openapi.json or GET /docs for formal schema discovery and human inspection.",
            "Build a valid BacktestSpec using one of the supported strategy pairings and timeframe 1D.",
            "Submit a run with POST /api/v1/backtests and expect 202 Accepted with a run envelope.",
            "Poll GET /api/v1/backtests/{run_id} until status becomes completed, failed, or cancelled.",
            "Read GET /api/v1/backtests/{run_id}/metrics, /trades, /equity, and /artifacts for analysis.",
            "Use POST /api/v1/backtests/compare to rank completed runs on total_return_pct.",
        ],
        "integration_rules": [
            "Only timeframe 1D is supported in the current engine.",
            "Only long-only backtests are supported.",
            "Valid strategy pairings are breakout_high + risk_or_time or moving_average_cross + moving_average_crossunder.",
            "validation_plan.split_mode must be date_ratio.",
            "Runs are asynchronous. Do not expect POST /api/v1/backtests to block until completion.",
            "Treat completed, failed, and cancelled as terminal statuses.",
            "metrics, trades, and equity responses include dataset_version and split_summary for traceability.",
            "Completed runs also expose downloadable artifacts for dataset_snapshot, metrics, trades, and equity.",
            "The outputs flags are accepted in the spec, but the current implementation persists the standard result artifacts for completed runs regardless.",
        ],
        "contract": build_contract(settings),
        "data_sources": list(DATA_SOURCE_DETAILS),
        "strategy_templates": [
            {
                "template_id": "breakout_risk_or_time",
                "name": "Breakout with stop, target, and max-hold",
                "description": (
                    "Daily breakout entry above the lookback high with risk-based or time-based exit."
                ),
                "entry_rule": {
                    "kind": "breakout_high",
                    "lookback_days": 20,
                },
                "exit_rule": {
                    "kind": "risk_or_time",
                    "max_hold_days": 12,
                    "stop_loss_pct": 0.05,
                    "take_profit_pct": 0.10,
                },
                "use_case": "Simple breakout hypothesis testing on frozen or synthetic daily bars.",
            },
            {
                "template_id": "moving_average_cross_daily",
                "name": "Moving average crossover",
                "description": (
                    "Daily close-driven moving average cross entry with moving average crossunder exit."
                ),
                "entry_rule": {
                    "kind": "moving_average_cross",
                    "fast_window": 20,
                    "slow_window": 50,
                },
                "exit_rule": {
                    "kind": "moving_average_crossunder",
                },
                "use_case": "Quick research on a real ticker like AAPL through Yahoo daily bars.",
            },
        ],
        "minimal_backtest_request": build_minimal_backtest_request(),
        "minimal_compare_request": build_minimal_compare_request(),
        "examples": [
            {
                "goal": "Discover the service contract before creating runs",
                "requests": [
                    {
                        "method": "GET",
                        "path": settings.api_prefix + "/capabilities",
                    },
                    {
                        "method": "GET",
                        "path": "/ai/context",
                    },
                ],
            },
            {
                "goal": "Run a simple AAPL daily moving average crossover backtest",
                "requests": [
                    {
                        "method": "POST",
                        "path": settings.api_prefix + "/backtests",
                        "json": build_minimal_backtest_request(),
                    }
                ],
            },
            {
                "goal": "Poll a run and then inspect its outputs",
                "requests": [
                    {
                        "method": "GET",
                        "path": settings.api_prefix + "/backtests/{run_id}",
                    },
                    {
                        "method": "GET",
                        "path": settings.api_prefix + "/backtests/{run_id}/metrics",
                    },
                    {
                        "method": "GET",
                        "path": settings.api_prefix + "/backtests/{run_id}/trades",
                    },
                    {
                        "method": "GET",
                        "path": settings.api_prefix + "/backtests/{run_id}/equity",
                    },
                    {
                        "method": "GET",
                        "path": settings.api_prefix + "/backtests/{run_id}/artifacts",
                    },
                ],
            },
            {
                "goal": "Compare two completed runs",
                "requests": [
                    {
                        "method": "POST",
                        "path": settings.api_prefix + "/backtests/compare",
                        "json": build_minimal_compare_request(),
                    }
                ],
            },
            {
                "goal": "Smoke-test a deterministic breakout strategy without remote data",
                "requests": [
                    {
                        "method": "POST",
                        "path": settings.api_prefix + "/backtests",
                        "json": build_breakout_backtest_request(),
                    }
                ],
            },
        ],
        "notes": [
            "Use synthetic_demo first when the bot is validating request shaping or lifecycle handling.",
            "Use yahoo_chart when the bot wants fast real-market hypothesis tests on daily bars.",
            "If the bot already owns a frozen dataset, inline_bars gives the strongest reproducibility guarantee.",
            "Only completed runs can be compared through POST /api/v1/backtests/compare.",
            "Artifacts list payloads are previews; GET /api/v1/backtests/{run_id}/artifacts/{artifact_type} downloads the full file.",
        ],
    }
    payload["assistant_prompt"] = render_ai_context_text(payload)
    return AIContextRead.model_validate(payload)


def render_ai_context_text(payload: dict[str, Any]) -> str:
    contract = payload["contract"]
    discovery = payload["discovery"]
    minimal_request = json.dumps(payload["minimal_backtest_request"], indent=2)

    lines = [
        f"{payload['service']} AI Context",
        "",
        f"Base URL: {payload['base_url']}",
        f"Purpose: {payload['purpose']}",
        f"Intended consumer: {payload['intended_consumer']}",
        "",
        "Discovery endpoints:",
        f"- root: {discovery['root']}",
        f"- docs: {discovery['docs']}",
        f"- openapi: {discovery['openapi']}",
        f"- capabilities: {discovery['capabilities']}",
        f"- ai_context: {discovery['ai_context']}",
        "",
        "Important constraints:",
        f"- supported_timeframes: {', '.join(contract['supported_timeframes'])}",
        f"- supported_data_sources: {', '.join(contract['supported_data_sources'])}",
        f"- supported_entry_rules: {', '.join(contract['supported_entry_rules'])}",
        f"- supported_exit_rules: {', '.join(contract['supported_exit_rules'])}",
        f"- validation_modes: {', '.join(contract['validation_modes'])}",
        f"- terminal_run_statuses: {', '.join(contract['terminal_run_statuses'])}",
        "",
        "Recommended workflow:",
    ]
    lines.extend(
        f"{index}. {step}"
        for index, step in enumerate(payload["recommended_workflow"], start=1)
    )
    lines.extend(
        [
            "",
            "Minimal moving-average backtest request:",
            "```json",
            minimal_request,
            "```",
            "",
            "Use POST /api/v1/backtests to create the run, then poll GET /api/v1/backtests/{run_id}.",
            "After completion, inspect GET /api/v1/backtests/{run_id}/metrics, /trades, /equity, and /artifacts.",
            "Use POST /api/v1/backtests/compare only with completed run_ids.",
        ]
    )
    return "\n".join(lines)
