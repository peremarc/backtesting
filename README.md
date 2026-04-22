# Backtesting Service

Servicio externo de `research/backtesting` para validar hipótesis, setups, estrategias y skills candidatas mediante
backtests reproducibles.

## Estado actual

El proyecto ya ofrece un MVP usable y operativo:

- API `FastAPI`
- persistencia local con `SQLite`
- ejecución asíncrona con worker en hilo
- engine `native_daily_ohlcv_replay`
- dataset reproducible `synthetic_demo`
- soporte para `inline_bars` si un cliente quiere aportar barras congeladas
- métricas, trades, equity curve y artifacts persistidos por `run_id`
- listado de runs, cancelación, `rerun` y comparación básica entre runs

Respecto al roadmap del repo:

- Fase 1: implementada
- Fase 2: implementada
- Pendiente: dataset real versionado, `walk-forward`, estrategias más expresivas e integración más rica con el bot principal

## Qué es y qué no es

Este repo sí es:

- un servicio histórico separado del bot principal
- un contrato API-first para lanzar runs reproducibles
- una base sobre la que luego se puede enchufar dataset real

Este repo no es:

- un bot live
- un broker gateway
- un host de código arbitrario
- una plataforma de optimización masiva en v1

## Stack actual

- `FastAPI`
- `SQLAlchemy`
- `SQLite`
- `ThreadPoolExecutor` para runs asíncronos

## Operación en este workspace

En este VPS la app corre en host mediante `project-up`, no como contenedor principal.

Comandos recomendados:

```bash
project-up backtesting
project-check backtesting
project-logs backtesting 120
project-down backtesting
```

Bind reservado:

- `http://127.0.0.1:15181`

Health:

- `GET http://127.0.0.1:15181/api/v1/health`

Playground gráfico:

- `GET http://127.0.0.1:15181/playground`
- `GET http://127.0.0.1:15181/docs`
- `GET http://127.0.0.1:15181/openapi.json`
- `GET http://127.0.0.1:15181/ai/context`

La UI actual está orientada a:

- seleccionar ticker, rango y timeframe diario
- lanzar un backtest de `moving_average_cross`
- inspeccionar métricas, trades, equity curve y artifacts del run

Discovery para bots y asistentes:

- `GET /api/v1/capabilities` para un contrato compacto y estable
- `GET /ai/context` para una guía más rica orientada a agentes
- `GET /ai/context?format=text` para contexto pegable como texto plano
- referencia humana ampliada en [docs/API.md](/opt/peremarc/workspace/apps/backtesting/docs/API.md)

## Desarrollo manual

Si quieres levantarlo sin `project-up`:

```bash
cp .env.example .env
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 15181 --reload
```

## API actual

- `GET /`
- `GET /docs`
- `GET /redoc`
- `GET /openapi.json`
- `GET /ai/context`
- `GET /ai/help`
- `GET /playground`
- `GET /api/v1/health`
- `GET /api/v1/capabilities`
- `POST /api/v1/backtests`
- `GET /api/v1/backtests`
- `GET /api/v1/backtests/{run_id}`
- `GET /api/v1/backtests/{run_id}/metrics`
- `GET /api/v1/backtests/{run_id}/trades`
- `GET /api/v1/backtests/{run_id}/equity`
- `GET /api/v1/backtests/{run_id}/artifacts`
- `GET /api/v1/backtests/{run_id}/artifacts/{artifact_type}`
- `POST /api/v1/backtests/{run_id}/cancel`
- `POST /api/v1/backtests/{run_id}/rerun`
- `POST /api/v1/backtests/compare`

## Contrato actual soportado

El cliente envía un `BacktestSpec` declarativo y versionado.

Actualmente el servicio soporta:

- `spec_version`: `backtest_spec.v1`
- `data.source_type`: `synthetic_demo`, `inline_bars` o `yahoo_chart`
- `data.timeframe`: solo `1D`
- `strategy.engine`: solo `native_daily_ohlcv_replay`
- `strategy.side`: solo `long`
- `entry_rule.kind`: `breakout_high` o `moving_average_cross`
- `exit_rule.kind`: `risk_or_time` o `moving_average_crossunder`
- `validation_plan.split_mode`: solo `date_ratio`

Notas útiles:

- `dataset_version` se calcula de forma determinista a partir del dataset congelado usado por el run
- el campo `outputs` forma parte del spec, pero la implementación actual persiste métricas, trades, equity y artifacts en todos los runs completados
- las respuestas de métricas, trades y equity exponen también `dataset_version` y `split_summary`
- para `yahoo_chart`, el `dataset_version` final se materializa con digest de barras reales devueltas por el proveedor

Ejemplo:

- [docs/backtest_spec.example.json](/opt/peremarc/workspace/apps/backtesting/docs/backtest_spec.example.json)
- [docs/backtest_spec.yahoo_ma.example.json](/opt/peremarc/workspace/apps/backtesting/docs/backtest_spec.yahoo_ma.example.json)
- [docs/API.md](/opt/peremarc/workspace/apps/backtesting/docs/API.md)

## Data sources actuales

- `synthetic_demo`: dataset determinista integrado para validar la API y el engine
- `inline_bars`: el cliente aporta `OHLCV` diario congelado por símbolo
- `yahoo_chart`: barras diarias reales descargadas desde Yahoo Finance chart API sin clave local

## Motor v1

El engine actual implementa:

- entrada `breakout_high`
- entrada `moving_average_cross`
- salida `risk_or_time`
- salida `moving_average_crossunder`
- sesgo `long`
- split `overall`, `in_sample` y `out_of_sample`
- fricción simple mediante `commission_bps` y `slippage_bps`

## Persistencia y artifacts

Persistencia local:

- base de datos SQLite en `data/backtesting.db`
- artifacts por run en `data/artifacts/<run_id>/`

Cada run completado persiste:

- resumen del run
- snapshots de métricas por scope
- trades simulados
- equity curve
- `dataset_snapshot.json`
- `metrics.json`
- `trades.json`
- `equity.json`

El artifact `dataset_snapshot.json` incluye:

- metadata general del dataset usado
- detalles de la fuente
- resumen por símbolo con `bars_digest`
- `split_summary` explícito para `overall`, `in_sample` y `out_of_sample`
- `bars_by_symbol` exportables por API

## Limitaciones actuales

- no hay dataset real versionado integrado todavía
- no hay `walk-forward`
- no hay intradía ni múltiples timeframes
- no hay optimización masiva ni portfolio optimization compleja
- no hay integración live con broker
- no hay integración rica todavía con `research_task` o `skill_candidate`

## Próximos pasos razonables

1. incorporar dataset real versionado
2. endurecer el contrato `BacktestSpec`
3. añadir más estrategias o templates de estrategia
4. añadir `walk-forward`
5. conectar el cliente desde el bot principal
