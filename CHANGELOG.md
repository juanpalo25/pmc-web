# Changelog

## [Unreleased] — Fase 4 (Instalador)

### Agregado
- **Lector de `Ventas PMC` con soporte del formato semanal (13 cols).** Detecta
  automáticamente si el archivo es el histórico original (33 cols, 13 meses) o
  la actualización semanal del sistema (fila 0 con filtros `<Todo>`, encabezado
  de AAAAMM en fila 3 cols 11-12, metadata en 11 columnas). Ambos conviven: la
  semilla inicial sigue funcionando y el upsert semanal pisa el mes en curso.
- **Estilo para el export .xlsx** (`pmc/export/estilo.py`): header azul `#1F4E78`
  con texto blanco, freeze panes, autofilter, zebra en filas impares, formato
  numérico automático según el nombre de columna (moneda, entero, fecha,
  decimal), wrap en "Detalle" de Alertas. Resumen con fechas formateadas y
  campos en negrita.
- Muestra `referencia/muestras/Ventas PMC semanal.xls` para fijar el formato
  semanal en tests.

### Corregido
- **Reintento de cargas que fallaron** (`UNIQUE constraint failed: carga.hash_sha256, carga.tipo`).
  `_abrir_carga` ahora hace UPSERT sobre `(hash, tipo)`: si existe una fila en
  estado `error` de un intento previo, la reutiliza en vez de romper. Resuelve el
  caso del usuario que subía un `v2` con contenido idéntico después de arreglar
  el lector.

### Documentado
- `docs/GUIA_NOMBRES_ARCHIVOS.md`: `Stock PMC` marcado como *(opcional)*. La
  fuente real del motor es `Bod - Stock por estado de deposito PMC`.
- `CLAUDE.md` compactado de 40.988 → 37.287 caracteres sin perder lógica del
  proyecto. §9 recortado (duplicaba §3/§3.3), §3.5 sin snapshot del 02/12, §6
  con la estructura del repo en lista en vez de árbol ASCII.
- **Nuevo default de `meses_cobertura` por rubro (16/12/26):** Comestibles 1.5,
  Cosmetica 4, resto 3. Antes era 2 en todos. Los cambios se persistieron como
  11 eventos en `PMC/Config/cambios/`, así que se replican a las 3 PCs al abrir
  la app. CLAUDE.md §5 actualizado.

### Agregado
- `instalar.cmd`: instalación completa en Windows. Detecta Python/Node (instala
  con winget si faltan), crea `.venv`, instala dependencias con `--trusted-host`
  para evitar problemas de certificado SSL, pide la ruta de la carpeta PMC,
  escribe `.env`, crea subcarpetas Entrada/ y Config/cambios/, aplica migraciones,
  ofrece rebuild si ya hay archivos, y crea el acceso directo "PMC" en el escritorio.
- `abrir_pmc.cmd`: launcher simple. Prioriza el Python del `.venv` y cae al del
  sistema si no existe. Usa `python -m streamlit` para evitar el problema del
  `.exe` bloqueado por antivirus corporativo.
- `actualizar.cmd`: `git pull` + deps + migraciones + mensaje de ok.
- `scripts/crear_shortcut.ps1`: crea el shortcut en el Desktop con ícono.
- `docs/instalacion_para_el_jefe.md` + PDF: guía paso a paso con lenguaje simple
  para los 3 usuarios (Juan, compañero y jefe).
- `docs/estado_proyecto.md`: checklist de lo hecho y pendiente, incluyendo
  la sincronización automática de OneDrive como pendiente bloqueante.

### Validado
Instalador corrido end-to-end desde PowerShell con pipe por stdin para la ruta.
Los 6 pasos ejecutaron OK; `.venv` quedó funcional; shortcut creado; `.env` apuntando
a la ruta correcta. La prueba real en PC limpia la hacen Juan y el compañero.

## Fase 3 (App Streamlit)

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
