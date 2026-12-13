# Changelog

## [Unreleased] — Fase 1 (Paridad)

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
