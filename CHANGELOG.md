# Changelog

## [Unreleased] — Fase 3 (App Streamlit)

### Agregado
- `app/`: entry point `Inicio.py` + pages/ con 9 páginas (Cargas, Calidad,
  Parámetros, Historial, Corridas, Resultados, Escenarios, Familias FMG, Export).
- `pmc/app/consultas.py`: SQL reutilizable por las páginas (resumen de estado,
  listado de cargas, chequeos de calidad, totales de corridas, sugerencias para
  familias FMG).
- `pmc/app/bloques.py`: catálogo de headers por bloque de salida del motor.
- `pmc/params/eventos_writer.py`: helper para que la app genere eventos en
  `PMC/Config/cambios/` y los aplique local al instante.
- `pmc/export/excel.py`: export de una corrida a `.xlsx` con todas las hojas de
  salida y una hoja Resumen.
- `pmc/engine/armar_entrada.py`: overrides nuevos para escenarios
  (`meses_cobertura_total`, `ignorar_confirmar`).
- `pmc/pipeline/correr_pmc.py`: expone los overrides + nota de corrida.
- Esquema 0008: `corrida.es_referencia`.

### Tests
114/114 verde. Smoke HTTP de las 9 páginas con Streamlit.

### Doc
`docs/testing_manual_fase3.md` con checklist por chunk (A, B, C).

## Fase 2 (Ingestor y eventos)

### Agregado
- `pmc/ingest/detectar.py`: regex con sufijo `vN`, 11 prefijos canónicos, dedupe por
  hash + tipo contra `carga` local de cada PC.
- `pmc/ingest/lectores/`: 9 lectores reales (stock_bod, stock_pmc, ventas, emitidos,
  forecast, fmg, kpi_lead_time, kpi_buffer, presupuesto) + 2 stubs (niveles_fmg,
  plazos_pago).
- `pmc/ingest/cargar.py`: Resolver con cache y cargador por tipo. Regla **OC "no
  informada"** (§3.3): al cargar emitidos, las OC con emisión ∈ [H_min, C] que no
  vinieron pasan a `no_informada`.
- `pmc/ingest/eventos.py`: aplica eventos JSON de `PMC/Config/cambios/` (alta/baja/
  modificación) a 9 tablas compartidas. Idempotente, orden por timestamp.
- `pmc/ingest/ingestor.py`: orquestador `detectar → leer → cargar → eventos`.
  CLI `python -m pmc.ingest`.
- `pmc/ingest/rebuild.py`: reconstruye base desde `Entrada/` + `cambios/`.
- `armar_entrada.py`: conversión hábiles → corridos para Proveedores
  (`ceil(h × 7 / 5)`) y reparto de familias FMG X entre SKU asignados por venta 3m
  (mayor resto, mínimo 1).
- Esquemas 0006 (fmg_familia + fmg_familia_sku) y 0007 (eventos + plazos hábiles).

### Cambiado
- CLAUDE.md §3: correcciones tras validar con muestras — forecast desde fila 5,
  fechas texto en emitidos, costos como texto en stock_bod.
- `settings`: se removieron `procesados` y `rechazados`; se agregó `cambios`.

### Tests
80/80 verde. Incluye end-to-end `rebuild → correr_pmc → paridad OK contra el libro`.

## Fase 1 (Paridad)

### Agregado
- Migración `migracion/semilla_paridad.py`: carga Stock/OCEmitidas/VentasMes del
  `Modelo_PMC.xlsx` en una tabla de staging (`_kit_hoja_raw`) para poder correr
  paridad sin esperar los exportes semanales de Fase 2.
- `pmc/engine/armar_entrada.py`: reconstruye el JSON de entrada desde SQLite con
  la misma forma (18 claves, anchos, orden) que produce `Actualizar_PMC.ps1` desde
  el Excel. Preserva claves literales del kit ("Mes PMC", "Cosmética", etc.).
- `pmc/engine/guardar_salida.py`: persiste los 17 bloques del motor en
  `resultado(corrida_id, bloque, orden, valores_json)` + `corrida`.
- `pmc/pipeline/correr_pmc.py`: pipeline end-to-end (armar → node → guardar) en
  un solo comando.
- `scripts/paridad.py`: comparador permanente. Lee las hojas de salida del libro
  y las compara contra una corrida guardada. Normaliza tildes y redondeos.
- Esquemas 0003 (`_kit_hoja_raw`), 0004 (`producto.modalidad_kit`), 0005
  (cols de apertura en forecast + `oc_linea.fecha_dep`).
- Tests `test_armar_entrada.py` y `test_paridad.py` (end-to-end con skip si falta kit).

### Cambiado
- `importar_configuracion`: ya no normaliza las claves ("Mes PMC" se guarda literal).
- `importar_rubros`: guarda el nombre tal cual del kit ("Cosmética") en `rubro.nombre`.
- `importar_proveedores`: usa `_n()` para plazo/verificación (preserva decimales).
- `importar_pendientes`: incluye `fecha_dep` (col 6 de la hoja Pendientes).
- `importar_forecast`: carga las 8 cols extra (override/share/apertura por modalidad).

### Resultado
Paridad 100% contra el libro: 12/12 bloques comparables idénticos
(PMC 474, AjustePMC 22, VentaMes 614, VentaFutura 6180, ControlForecast 1001,
CoberturaCalc 313, FMGCalc 68, IngresosCalc 2609, DetalleOC 6809, Alertas 5281,
Prioritarios 469, BajaRotacion 4922). VentaLocal y Excedentes se saltean porque
el kit las documenta como "no se escriben en el libro". Despachos y Seguimiento
están vacíos en ambos.

## Fase 0 (Esqueleto)

### Agregado
- Estructura inicial del repo (ver CLAUDE.md §6).
- Base SQLite con migraciones por archivos .sql (`pmc/db.py`, `pmc/schema/0001_init.sql`).
- Configuración por `.env` (`pmc/config.py`).
- Motor del kit versionado en `pmc/engine/Calculo_PMC.js` (caja negra hasta Fase 5) + `run_engine.js`.
- Stubs `armar_entrada.py` y `guardar_salida.py`.
- Migración inicial `migracion/importar_modelo_actual.py`: carga en SQLite los parámetros, productos, OC semilla, forecast dic-26, tablas editables del kit y el histórico de ventas.
- `scripts/paridad.py` (esqueleto).
- Tests mínimos (`tests/test_db.py`).
