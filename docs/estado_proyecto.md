# Estado del proyecto PMC Web

> Actualizado: 2026-12-15

## Qué está listo

### Fase 0 — Esqueleto y migración desde el kit
- [x] Repo público-privado en GitHub (`juanpalo25/pmc-web`), `.gitignore` que bloquea datos reales.
- [x] Base SQLite local (`data/pmc.sqlite`) con migraciones por archivos `.sql`.
- [x] Migración inicial del `Modelo_PMC.xlsx` + `Historico_PMC.csv`:
  - 25.589 productos, 269 proveedores, 2.985 OC semilla, 387 marcas sin reposición,
    469 FMG, 150.601 filas de histórico de ventas.
  - Mes PMC 2027-01, corte 2026-12-02, transición 2026-12-17 (valores del kit).

### Fase 1 — Paridad del motor desde SQLite
- [x] `pmc/engine/Calculo_PMC.js` versionado del kit (caja negra hasta Fase 5).
- [x] `armar_entrada.py`: reconstruye el JSON de entrada desde SQLite con la forma
  exacta que hoy produce `Actualizar_PMC.ps1`.
- [x] `pmc/pipeline/correr_pmc.py`: pipeline end-to-end.
- [x] `scripts/paridad.py`: comparador permanente contra el libro.
- [x] **Paridad 100% contra `Modelo_PMC.xlsx`**: 12/12 bloques comparables idénticos
  (PMC 474 líneas, DetalleOC 6.809, Alertas 5.281, Prioritarios 469, BajaRotacion 4.922…).

### Fase 2 — Ingestor y eventos
- [x] Detector de archivos: regex con sufijo `vN`, 11 prefijos canónicos, dedupe por hash.
- [x] Lectores por tipo: `stock_bod`, `stock_pmc`, `ventas`, `emitidos`, `forecast`,
  `fmg`, `kpi_lead_time`, `kpi_buffer`, `presupuesto` (todos validados contra muestras reales).
- [x] Stubs de lectores sin muestra: `niveles_fmg`, `plazos_pago`.
- [x] Cargador con **regla OC "no informada"** por ventana de 2 meses por emisión (§3.3 de `CLAUDE.md`).
- [x] Eventos de configuración: cada cambio se guarda como JSON en
  `PMC/Config/cambios/` y se aplica localmente al instante. Reemplaza al
  `parametros.json` único del diseño viejo.
- [x] CLI `python -m pmc.ingest`: procesa `Entrada/` + eventos.
- [x] `pmc/ingest/rebuild.py`: reconstruye base vacía desde Entrada + cambios.
- [x] Conversión hábiles → corridos en `armar_entrada` (`ceil(h × 7 / 5)`).
- [x] Reparto automático de familias FMG X entre SKU asignados por venta de los
  últimos 3 meses (mayor resto, mínimo 1).

### Fase 3 — App Streamlit local
9 páginas, todas con tests que arrancan HTTP 200:
- [x] **Inicio** — dashboard con KPIs de datos, corridas, OC, maestro.
- [x] **Cargas** — tabla de archivos procesados + botón "Actualizar" que corre el ingestor.
- [x] **Calidad de datos** — SKU sin costo, OC no informada, OC "confirmar" sin fecha,
  familias FMG sin SKU asignados.
- [x] **Parámetros** — ABM de Cobertura, Proveedores (plazo + pago), Presupuesto,
  Esenciales, FMG mínimos (SKU), Marcas sin reposición. Cada edición genera un
  evento que se replica a los otros equipos.
- [x] **Historial** — lectura de `cambio_log` con filtros por usuario/tabla.
- [x] **Corridas** — lanzar PMC con overrides, marcar corridas como Referencia,
  comparar dos corridas (delta $ / unidades / líneas).
- [x] **Resultados** — un tab por bloque del motor, filtros rápidos, descarga CSV.
- [x] **Escenarios** — variar meses de cobertura (todos los rubros) + toggle
  "OC confirmar: contar / no contar". Comparación contra Referencia.
- [x] **Familias FMG** — asignación asistida SKU → familia X con sugerencias por
  marca y tokens de descripción.
- [x] **Export** — descargar corrida como `.xlsx` con una hoja por bloque.

### Testing
- [x] 114/114 tests automatizados pasan.
- [x] Smoke HTTP de las 9 páginas de la app.
- [x] Prueba end-to-end: rebuild desde cero → correr PMC → paridad OK.

### Documentación
- [x] `CLAUDE.md`: contexto permanente del proyecto.
- [x] `docs/GUIA_NOMBRES_ARCHIVOS.md`: formato de nombre esperado para los subir.
- [x] `docs/DEFINICIONES_14-12.md`: decisiones del 14/12 (operación con 3 usuarios, OC no informada, hábiles, familias, nuevos archivos).
- [x] `docs/testing_manual_fase3.md`: checklist de prueba manual de la app.
- [x] `docs/guia_uso_app.md` + `docs/guia_uso_app.pdf`: guía para el jefe
  (regenerable con `python -m scripts.generar_pdf_guia`).

---

## Qué está pendiente

### Cosas sobre OneDrive / SharePoint (bloqueante para operar con los 3 equipos)
- [ ] **Sincronización automática de `PMC/` del SharePoint** en los 3 equipos.
  Hoy Juan tiene configurada una carpeta local en su OneDrive personal; falta que:
  - [ ] Juan logre "Sincronizar" o "Agregar acceso directo" la carpeta compartida
    desde el SharePoint (bloqueado por no encontrar el botón; puede ser una
    política corporativa).
  - [ ] Lo mismo en la PC del jefe y del compañero.
  - [ ] Una vez sincronizada, cada `.env` apunta a esa ruta (en lugar de la local actual).
  - [ ] Verificar que los `.json` que escriba la app en `Config/cambios/` suben a OneDrive sin error.
- [ ] **Plan B si sync no funciona**: crear carpeta compartida de OneDrive común
  (controlada por Juan) o seguir con copia manual de archivos entre equipos.

### Archivos sin muestra todavía
- [ ] **`Plazos de Pago Proveedores`**: Juan tiene el histórico, falta pasarlo a Excel
  con una plantilla y cerrar las columnas.
- [ ] **`Niveles FMG`**: los mínimos de góndola que informa Sole.
- [ ] Confirmar con Administración la plantilla propuesta para `Presupuesto PMC`
  (hoy: `Mes (AAAA-MM) · Rubro · Monto a costo`).

### Fase 4 — Instalador
- [ ] `instalar.cmd`: script de instalación para un equipo limpio.
  - [ ] Detectar e instalar Python 3.12+ con `winget` si no está.
  - [ ] Detectar e instalar Node 20 LTS con `winget` si no está.
  - [ ] Crear `.venv`, instalar `requirements.txt`, `npm install` en `pmc/engine/`.
  - [ ] Preguntar la ruta de OneDrive/PMC y escribir el `.env`.
  - [ ] Crear acceso directo "PMC" en el escritorio con un `.cmd` que lanza Streamlit.
  - [ ] Primera apertura reconstruye la base desde `PMC/Entrada` + `Config/cambios`.
- [ ] `actualizar.cmd`: `git pull` + migraciones nuevas.
- [ ] `abrir_pmc.cmd`: lanza `streamlit run app\Inicio.py` sin que el usuario abra consola.
- [ ] README para el jefe explicando qué hace cada icono.
- [ ] Prueba de instalación en una PC limpia (compañero o jefe).

### Fase 5 — Mejoras del motor
Por prioridad (ver §4b de `CLAUDE.md`):
1. [ ] Forecast sin apertura Compra/Consignación (eliminar cols 9-12 de hoja Forecast).
2. [ ] Escenario "OC confirmar" nativo en el motor (hoy se hace vía toggle en `armar_entrada`).
3. [ ] Plazos en días hábiles con calendario de feriados reales (hoy se convierten a corridos).
4. [ ] Alertas agrupadas y priorizadas (ej. "emisión vencida por $", "quiebres por fecha").
5. [ ] Sugerencia de compra por local (postergada; regla C2 dice "solo compañía").

### Otras mejoras posibles (no bloqueantes)
- [ ] Escenarios granulares: variar `meses_cobertura` por rubro / proveedor / marca
  (hoy solo "total").
- [ ] Botón "Guardar escenario como oficial" en la pantalla Escenarios.
- [ ] Vista calendario de las OC a emitir (la hoja PMC ordenada por fecha).
- [ ] Alertas por mail al terminar una corrida con muchos errores.
- [ ] Más pruebas con casos del jefe: familias X concretas, overrides de proveedores.

---

## Cómo verificar el estado en cualquier momento

Desde la raíz del repo:

```powershell
# Tests
python -m pytest tests/ -q

# Corrida completa + paridad
python -m pmc.pipeline.correr_pmc
python -m scripts.paridad --libro referencia\kit\Modelo_PMC.xlsx

# App
python -m streamlit run app\Inicio.py
```

Última ejecución exitosa documentada: **Fase 3 cerrada, 114/114 tests, paridad OK**.
