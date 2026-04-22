# Backtesting Service

Servicio externo de `research/backtesting` para validar hipótesis, setups, estrategias y skills candidatas mediante
backtests reproducibles.

## Estado actual

La primera implementación mínima ya aterriza un flujo usable:

- API `FastAPI`
- persistencia local con `SQLite`
- ejecución asíncrona con worker en hilo
- engine `native_daily_ohlcv_replay`
- dataset reproducible `synthetic_demo`
- soporte para `inline_bars` si un cliente quiere traer barras congeladas
- métricas, trades, equity curve y artifacts persistidos por `run_id`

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

## Quick Start

```bash
cp .env.example .env
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

## Endpoints disponibles

- `GET /api/v1/health`
- `GET /api/v1/capabilities`
- `POST /api/v1/backtests`
- `GET /api/v1/backtests/{run_id}`
- `GET /api/v1/backtests/{run_id}/metrics`
- `GET /api/v1/backtests/{run_id}/trades`
- `GET /api/v1/backtests/{run_id}/equity`
- `GET /api/v1/backtests/{run_id}/artifacts`
- `POST /api/v1/backtests/{run_id}/cancel`

## Contrato mínimo del spec

El cliente envía un `BacktestSpec` declarativo y versionado:

- universo
- origen de datos
- rango temporal
- regla de entrada
- regla de salida
- modelo de ejecución
- plan de validación

Ejemplo:

- [docs/backtest_spec.example.json](/opt/peremarc/workspace/apps/backtesting/docs/backtest_spec.example.json)

## Data sources actuales

- `synthetic_demo`: dataset determinista integrado para validar la API y el engine
- `inline_bars`: el cliente aporta `OHLCV` diario congelado por símbolo

## Motor v1

El engine actual implementa:

- entrada `breakout_high`
- salida `risk_or_time`
- sesgo `long`
- split `in_sample` y `out_of_sample`

## Artefactos persistidos

Cada run persiste:

- resumen del run
- snapshots de métricas por scope
- trades simulados
- equity curve
- archivos JSON en `data/artifacts/<run_id>/`

## Siguientes pasos naturales

1. incorporar dataset real versionado
2. endurecer el contrato `BacktestSpec`
3. añadir más estrategias/skills candidatas
4. exponer compare/rerun
5. conectar el cliente desde el bot principal
