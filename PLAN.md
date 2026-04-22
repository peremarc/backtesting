  # PLAN.md

  ## Visión

  Construir una plataforma de `research/backtesting` separada del bot de trading principal.

  Este repositorio no debe ser un bot de ejecución ni un brain de trading completo. Debe ser un servicio especializado
  en:

  - ejecutar backtests reproducibles
  - validar hipótesis, setups, estrategias y skills candidatas
  - producir métricas, equity curves y trazas comparables
  - exponer resultados por API para que otras apps los consuman

  La plataforma debe ser:

  - broker-independent
  - declarativa
  - reproducible
  - versionable
  - reutilizable desde varias aplicaciones
  - lo bastante simple para una v1 útil

  ---

  ## Estado de implementación actual

  Estado resumido del repo a fecha de esta documentación:

  - Fase 1: implementada
  - Fase 2: implementada
  - Extras ya disponibles: listado de runs, `rerun`, `compare`, `download_url` por artifact y export de artifacts por API
  - Pendiente del roadmap largo: dataset real versionado, `walk-forward`, estrategias más expresivas,
    integración más rica con `research_task` y `skill_candidate`, más universos o timeframes y posible adapter a
    `LEAN`

  ---

  ## Objetivo principal

  Permitir que un cliente externo, como el bot de trading principal, pueda recorrer este flujo:

  1. formular una hipótesis
  2. traducirla a un `BacktestSpec`
  3. enviar el spec al servicio
  4. ejecutar el experimento histórico
  5. recuperar métricas y artefactos
  6. decidir si la hipótesis merece:
     - descarte
     - research adicional
     - paper trading
     - promoción a regla o skill candidata

  ---

  ## Alcance v1

  La primera versión debe centrarse en un problema acotado:

  - mercado: acciones USA
  - datos: `OHLCV` diario
  - timeframe: `1D`
  - sesgo inicial: estrategias long y setups diarios
  - ejecución: simulación simple con comisión y slippage
  - validación: `in-sample` y `out-of-sample`
  - outputs: trades, equity curve, métricas básicas y trazabilidad completa

  Capacidades mínimas:

  - crear un run de backtest por API
  - ejecutar el run de forma asíncrona
  - persistir `spec`, estado, métricas y artefactos
  - consultar el resultado por `run_id`
  - devolver trades simulados y equity curve
  - congelar `dataset_version` y supuestos para reproducibilidad

  ---

  ## No objetivos v1

  Esta primera versión no debe intentar resolver:

  - microestructura real
  - Level 2 / order book
  - intradía fino
  - optimización masiva de parámetros
  - portfolio optimization compleja
  - live trading
  - ejecución contra broker
  - notebooks embebidos como pieza principal del producto
  - ejecución remota de código arbitrario enviado por el cliente

  ---

  ## Principios de diseño

  ### 1. Servicio separado

  La plataforma vive en un repositorio y despliegue propios.

  Razones:

  - no inflar el bot principal
  - aislar dependencias pesadas
  - permitir evolución independiente
  - poder reutilizar el servicio desde otras apps
  - separar mejor `runtime trading` de `historical research`

  ### 2. Contrato declarativo

  El cliente no envía Python arbitrario. Envía un `BacktestSpec` versionado.

  Eso mejora:

  - seguridad
  - reproducibilidad
  - trazabilidad
  - comparabilidad entre runs

  ### 3. Reproducibilidad fuerte

  Cada run debe dejar claro:

  - `spec_version`
  - `engine`
  - `dataset_version`
  - `start_date`
  - `end_date`
  - fricción usada
  - reglas aplicadas
  - timestamps del run

  ### 4. Motor propio v1

  La v1 debe usar un motor propio, por ejemplo:

  - `native_daily_ohlcv_replay`

  Más adelante se podrá evaluar:

  - `LEAN`
  - otros engines internos
  - adaptadores externos

  Pero no quiero acoplar la v1 a una librería externa como dependencia estructural del core.

  ### 5. API-first

  El servicio debe ser consumible por otras aplicaciones.

  La API es el contrato principal del sistema.

  ---

  ## Arquitectura funcional

  ### Cliente
  Aplicación externa que solicita validación histórica.

  Ejemplos:

  - bot de trading principal
  - UI de research
  - script interno
  - notebook cliente

  ### API
  Recibe `BacktestSpec`, crea runs, consulta estado y sirve resultados.

  ### Orquestación de runs
  Gestiona cola, estados y workers.

  ### Engine
  Ejecuta la simulación histórica.

  ### Persistencia
  Guarda runs, métricas, artifacts y snapshots de dataset.

  ### Dataset layer
  Sirve datos históricos congelados y versionados.

  ---

  ## Entidades principales

  ### BacktestRun
  Representa una ejecución concreta.

  Campos sugeridos:

  - `run_id`
  - `status`
  - `engine`
  - `spec_version`
  - `dataset_version`
  - `submitted_at`
  - `started_at`
  - `completed_at`
  - `requested_by`
  - `source_app`
  - `error_code`
  - `error_message`

  ### BacktestSpec
  Especificación declarativa del experimento.

  Campos top-level:

  - `spec_version`
  - `name`
  - `description`
  - `source`
  - `target`
  - `universe`
  - `data`
  - `strategy`
  - `execution_model`
  - `validation_plan`
  - `outputs`
  - `metadata`

  ### BacktestTrade
  Trade simulado persistido por run.

  ### BacktestMetricSnapshot
  Resumen comparable del resultado.

  ### DatasetSnapshot
  Versión concreta del dataset usado por el run.

  ### BacktestArtifact
  Referencias a equity curve, daily stats, trades export, etc.

  ---

  ## API actual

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

  ---

  ## Metodología de validación

  Quiero evitar overfitting desde el diseño.

  Reglas mínimas:

  - separar `in-sample` y `out-of-sample`
  - no promover cambios por un único run bonito
  - conservar thresholds explícitos
  - preferir validación posterior adicional en `paper`
  - dejar claro que un backtest no equivale a edge real

  La secuencia correcta debe ser:

  - observación
  - hipótesis
  - backtest
  - validación fuera de muestra
  - paper/replay adicional
  - promoción controlada

  ---

  ## Integración con el bot principal

  Este servicio no decide trades live.

  El bot principal seguirá siendo quien:

  - formule hipótesis
  - abra research tasks
  - gestione memory y journal
  - evalúe si promover una mejora
  - mantenga policy y control

  Este servicio solo debe responder bien a:

  - “ejecuta este experimento”
  - “dame su resultado”
  - “dame sus artefactos”

  ---

  ## Roadmap

  ### Fase 1
  - [x] scaffolding del servicio
  - [x] modelo `BacktestRun`
  - [x] `BacktestSpec` v1
  - [x] engine `native_daily_ohlcv_replay`
  - [x] runs asíncronos
  - [x] métricas básicas
  - [x] trades + equity curve

  ### Fase 2
  - [x] comparación entre runs
  - [x] dataset snapshots más explícitos
  - [x] artifacts exportables
  - [x] mejor trazabilidad de splits `in/out of sample`

  ### Fase 3
  - [ ] walk-forward
  - [ ] strategy templates más expresivos
  - [ ] integración más rica con `skill_candidate` y `research_task`

  ### Fase 4
  - [ ] posible adapter a `LEAN`
  - [ ] soportar más universos o más timeframes
  - [ ] UI propia si realmente hace falta

  ---

  ## Criterios de aceptación MVP

  La v1 estará bien si:

  - un cliente puede enviar un `BacktestSpec`
  - el servicio ejecuta el run de forma asíncrona
  - el run queda persistido y es reproducible
  - el resultado devuelve trades, equity y métricas
  - existe `dataset_version`
  - el servicio puede ser usado por el bot principal sin acoplar el runtime live
  - el diseño sigue siendo pequeño, claro y mantenible
