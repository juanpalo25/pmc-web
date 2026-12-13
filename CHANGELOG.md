# Changelog

## [Unreleased] — Fase 0

### Agregado
- Estructura inicial del repo (ver CLAUDE.md §6).
- Base SQLite con migraciones por archivos .sql (`pmc/db.py`, `pmc/schema/0001_init.sql`).
- Configuración por `.env` (`pmc/config.py`).
- Motor del kit versionado en `pmc/engine/Calculo_PMC.js` (caja negra hasta Fase 5) + `run_engine.js`.
- Stubs `armar_entrada.py` y `guardar_salida.py`.
- Migración inicial `migracion/importar_modelo_actual.py`: carga en SQLite los parámetros, productos, OC semilla, forecast dic-26, tablas editables del kit y el histórico de ventas.
- `scripts/paridad.py` (esqueleto).
- Tests mínimos (`tests/test_db.py`).
