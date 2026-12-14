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

## Chunk B — Parámetros, Historial, Corridas

### Parámetros

- [ ] Sidebar muestra el usuario actual.
- [ ] Tab **Cobertura**:
  - [ ] Guardar con rubro/proveedor/meses crea un evento en `PMC/Config/cambios/`.
  - [ ] La tabla se actualiza inmediatamente con el nuevo valor.
  - [ ] Eliminar hace la baja (el par desaparece de la tabla).
- [ ] Tab **Proveedores**:
  - [ ] El buscador filtra por nombre.
  - [ ] Guardar plazo/verif en hábiles + pago genera el evento y actualiza la fila (columna `override_app` → 1).
- [ ] Tab **Presupuesto**:
  - [ ] Guardar con (mes, rubro, monto) crea entrada con estado `CARGADO`.
  - [ ] Eliminar borra la combinación (mes, rubro).
- [ ] Tab **Esenciales**:
  - [ ] Guardar con (SKU, local, mínimo) inserta la fila.
  - [ ] Si dejás vacío el SKU, los botones quedan deshabilitados.
- [ ] Tab **FMG mínimos (SKU)**:
  - [ ] Si no hay versiones de FMG cargadas, muestra el error del handler y no rompe.
- [ ] Tab **Marcas sin reposición**:
  - [ ] El buscador filtra.
  - [ ] Guardar con activa=False desactiva el bloqueo.
- [ ] Cualquier error del handler (FK, etc.) aparece como `st.error`.

### Historial

- [ ] Tabla muestra los eventos más recientes primero.
- [ ] Filtro por usuario funciona.
- [ ] Filtro por tabla funciona.
- [ ] Download CSV incluye todas las columnas visibles.

### Corridas

- [ ] Botón **Correr PMC** sin overrides ejecuta el pipeline y crea una nueva corrida.
  - [ ] Si el motor falla, aparece un `st.error` con el mensaje (sin romper la app).
- [ ] Con overrides numéricos, se usan como `Mes PMC`/`Corte de stock`.
- [ ] Con overrides no numéricos, se muestra error de validación antes de correr.
- [ ] Tabla de corridas muestra Líneas PMC y flag Referencia.
- [ ] Al marcar/desmarcar Referencia, el flag se persiste y la tabla se refresca.
- [ ] Comparador de corridas muestra 3 métricas con delta en $, unidades y líneas.
- [ ] Si elegís la misma corrida en A y B, muestra "elegí dos distintas".

## Chunk C — Resultados, Escenarios, Familias FMG, Export

### Resultados

- [ ] Selector de corrida muestra el flag "⭐ ref" cuando la corrida es Referencia y la nota.
- [ ] Métricas superiores: Líneas PMC, Monto $, Unidades.
- [ ] Un tab por bloque con filas > 0 en la corrida.
- [ ] Headers de cada tab son los del kit (ej. PMC = 13 columnas con "Proveedor", "Marca", …).
- [ ] Filtros multiselect aparecen en columnas string con 2-20 valores únicos.
- [ ] Download CSV por tab.

### Escenarios

- [ ] Toggle "Sobrescribir meses de cobertura" + input numérico que se habilita cuando lo marco.
- [ ] Toggle "OC Confirmar: contar como no-confirmar".
- [ ] Al correr, la corrida resultante queda guardada con la nota.
- [ ] Si hay corridas Referencia, aparece el selector para comparar.
- [ ] Después de correr, la sección "Comparación" muestra 3 métricas con delta vs la referencia elegida.
- [ ] Si el motor falla, aparece `st.error` con el mensaje.

### Familias FMG

- [ ] La lista muestra familias ordenadas por "SKU asignados ASC" (primero las sin SKU).
- [ ] Al seleccionar una familia, los candidatos salen con score y tokens.
- [ ] Al confirmar la selección se crean eventos `fmg_familia_sku` alta (1 por SKU).
- [ ] Botón "Quitar asignaciones" solo habilitado si hay asignaciones a quitar.
- [ ] SKU asignados a OTRA familia **no** aparecen en los candidatos.

### Export

- [ ] Botón "Generar .xlsx" dispara el armado y habilita "Descargar".
- [ ] El archivo descargado tiene:
  - [ ] Hoja "Resumen" con los campos de `corrida`.
  - [ ] Una hoja por bloque (PMC, AjustePMC, VentaMes, …). Los nombres pueden estar truncados a 31 chars.
  - [ ] Primera fila de cada hoja = headers del kit.
- [ ] Abrir en Excel: las columnas de fecha (serial Excel) salen como número; aplicar formato "Fecha" las muestra legibles.

## Issues conocidos

- Al editar `.env` hay que reiniciar Streamlit (no re-lee automáticamente).
- `os.getlogin()` puede fallar si se corre en un Task Scheduler sin usuario interactivo
  (cae al env var `USERNAME`).
