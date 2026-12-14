# Checklist de prueba manual — App Streamlit (Fase 3)

Abrí la app con:

```powershell
streamlit run app\Inicio.py
```

Se abre en `http://localhost:8501`.

## Chunk A — Inicio, Cargas, Calidad

### Inicio

- [ ] Sidebar muestra el usuario (nombre de Windows) y la ruta `ONEDRIVE_PMC`.
- [ ] Si `.env` no tiene `ONEDRIVE_PMC` aparece un warning en el sidebar.
- [ ] Sección **Datos** muestra 4 métricas (Cargas total/OK/error y Eventos aplicados).
- [ ] Sección **Corridas** muestra la última corrida con mes, corte, estado, fin.
- [ ] Sección **OC** muestra 3 métricas (abiertas, no informadas, "confirmar" sin fecha).
- [ ] Sección **Maestro** muestra total de productos, Sin clasificar y Familias FMG sin SKU.
- [ ] El bloque "¿Cómo usar la app?" se despliega al clickear.

### Cargas

- [ ] Botón **Actualizar** deshabilitado si no hay `ONEDRIVE_PMC` configurado.
- [ ] Con `ONEDRIVE_PMC` seteado, al tocar Actualizar:
  - [ ] Procesa archivos nuevos en `PMC/Entrada` (muestra spinner).
  - [ ] Muestra un `success` con resumen (procesados / rechazados / eventos aplicados).
  - [ ] Si hay rechazados por nombre, aparece el expander con la tabla.
  - [ ] Si hay archivos con error, aparece el expander con el motivo.
- [ ] La tabla del historial muestra las cargas, más reciente primero.
- [ ] Filtros por Tipo, Estado y búsqueda en Archivo funcionan.
- [ ] Botón **Descargar CSV** descarga el filtro actual con BOM UTF-8 (Excel lo abre bien).

### Calidad de datos

- [ ] 4 métricas superiores: SKU sin costo, OC no informadas, OC confirmar, Familias sin SKU.
- [ ] Tab **SKU sin costo**:
  - [ ] Solo lista SKU con `modalidad='Sin clasificar'` y `activo=1`.
  - [ ] Muestra stock total y venta histórica como columnas.
- [ ] Tab **OC no informadas**:
  - [ ] Filas donde `estado='no_informada'`.
  - [ ] Columna "Monto pend." suma `pendiente × costo`.
- [ ] Tab **OC confirmar sin fecha**:
  - [ ] Filas con `confirmar=1 AND fecha_reestimada IS NULL`.
- [ ] Tab **Familias sin SKU**:
  - [ ] Familias con `minimo IS NOT NULL` y 0 SKU en `fmg_familia_sku`.
- [ ] Cada tab permite descargar CSV.
- [ ] Si no hay filas en una categoría, se muestra mensaje de éxito en verde.

## Notas de performance

- Con 150k filas de ventas, el historial de cargas y Calidad siguen respondiendo
  rápido porque son consultas agregadas pequeñas.
- Si una página tarda > 2 s en cargar, abrir DevTools → Network y mirar si
  Streamlit está re-ejecutando toda la base (`cache_resource` debería estar activo).

## Issues conocidos

- Al editar `.env` hay que reiniciar Streamlit (no re-lee automáticamente).
- `os.getlogin()` puede fallar si se corre en un Task Scheduler sin usuario interactivo
  (cae al env var `USERNAME`).
