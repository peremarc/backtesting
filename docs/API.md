# API Reference

Esta guía resume la superficie real de la API y el flujo recomendado para clientes automáticos como `trading-research-app`.

## Discovery

Puntos de entrada recomendados:

- `GET /`
- `GET /docs`
- `GET /redoc`
- `GET /openapi.json`
- `GET /api/v1/capabilities`
- `GET /ai/context`
- `GET /ai/context?format=text`
- `GET /ai/help`
- `GET /playground`

Rol de cada uno:

- `GET /` devuelve metadata mínima del servicio y enlaces a discovery.
- `GET /docs` y `GET /openapi.json` exponen el contrato formal `FastAPI/OpenAPI`.
- `GET /api/v1/capabilities` da un resumen corto y estable de capacidades soportadas.
- `GET /ai/context` da una guía compacta orientada a asistentes y bots.
- `GET /ai/context?format=text` devuelve esa misma guía en texto plano, útil para pegarla como prompt o contexto.
- `GET /playground` ofrece una UI sencilla para probar el flujo manualmente.

## Recommended Bot Flow

Orden recomendado:

1. llamar `GET /api/v1/capabilities`
2. llamar `GET /ai/context` si el bot necesita guía adicional o ejemplos
3. construir un `BacktestSpec` válido
4. enviar `POST /api/v1/backtests`
5. hacer polling a `GET /api/v1/backtests/{run_id}` hasta estado terminal
6. leer `metrics`, `trades`, `equity` y `artifacts`
7. comparar runs completados con `POST /api/v1/backtests/compare`

Estados de run:

- `queued`
- `running`
- `cancel_requested`
- `completed`
- `failed`
- `cancelled`

Estados terminales:

- `completed`
- `failed`
- `cancelled`

Scopes de resultados:

- `overall`
- `in_sample`
- `out_of_sample`

Artifacts exportables:

- `dataset_snapshot`
- `metrics`
- `trades`
- `equity`

## Current Contract

`BacktestSpec` actualmente soportado:

- `spec_version`: `backtest_spec.v1`
- `data.source_type`: `synthetic_demo`, `inline_bars`, `yahoo_chart`
- `data.timeframe`: solo `1D`
- `strategy.engine`: solo `native_daily_ohlcv_replay`
- `strategy.side`: solo `long`
- `validation_plan.split_mode`: solo `date_ratio`

Combinaciones válidas de estrategia:

- `breakout_high` + `risk_or_time`
- `moving_average_cross` + `moving_average_crossunder`

Notas relevantes:

- `POST /api/v1/backtests` es asíncrono y devuelve `202 Accepted`.
- `metrics`, `trades` y `equity` incluyen `dataset_version` y `split_summary`.
- `outputs` forma parte del spec, pero hoy el backend persiste igualmente los artifacts estándar al completar un run.
- `yahoo_chart` depende de un proveedor externo y puede estar sujeto a cambios o rate limiting.

## Endpoint Reference

Discovery y ayuda:

- `GET /`
- `GET /docs`
- `GET /redoc`
- `GET /openapi.json`
- `GET /playground`
- `GET /ai/context`
- `GET /ai/help`

Sistema:

- `GET /api/v1/health`
- `GET /api/v1/capabilities`

Runs:

- `POST /api/v1/backtests`
- `GET /api/v1/backtests`
- `GET /api/v1/backtests/{run_id}`
- `POST /api/v1/backtests/{run_id}/cancel`
- `POST /api/v1/backtests/{run_id}/rerun`

Resultados:

- `GET /api/v1/backtests/{run_id}/metrics`
- `GET /api/v1/backtests/{run_id}/trades`
- `GET /api/v1/backtests/{run_id}/equity`
- `GET /api/v1/backtests/{run_id}/artifacts`
- `GET /api/v1/backtests/{run_id}/artifacts/{artifact_type}`

Comparación:

- `POST /api/v1/backtests/compare`

## Example Requests

Ejemplo mínimo para un cruce de medias sobre `AAPL` con Yahoo diario:

```json
{
  "spec_version": "backtest_spec.v1",
  "name": "aapl-daily-ma-cross",
  "source": {
    "source_app": "trading-research-app",
    "requested_by": "strategy-hypothesis-agent"
  },
  "target": {
    "hypothesis_code": "ma_cross_aapl_daily_v1"
  },
  "universe": {
    "symbols": ["AAPL"]
  },
  "data": {
    "source_type": "yahoo_chart",
    "timeframe": "1D",
    "start_date": "2025-04-22",
    "end_date": "2026-04-22"
  },
  "strategy": {
    "engine": "native_daily_ohlcv_replay",
    "side": "long",
    "entry_rule": {
      "kind": "moving_average_cross",
      "fast_window": 20,
      "slow_window": 50
    },
    "exit_rule": {
      "kind": "moving_average_crossunder"
    }
  },
  "execution_model": {
    "initial_cash": 100000,
    "position_size_pct": 0.25,
    "commission_bps": 5,
    "slippage_bps": 2
  },
  "validation_plan": {
    "split_mode": "date_ratio",
    "train_ratio": 0.7
  },
  "outputs": {
    "include_trades": true,
    "include_equity": true
  }
}
```

Comparación mínima:

```json
{
  "run_ids": ["btrun_first", "btrun_second"],
  "headline_metric": "total_return_pct"
}
```

## Related Files

- `docs/backtest_spec.example.json`
- `docs/backtest_spec.yahoo_ma.example.json`
