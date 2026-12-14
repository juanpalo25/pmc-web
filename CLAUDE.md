# CLAUDE.md — PMC Web (Plan Mensual de Compras)

> Contexto permanente para Claude Code. Leelo completo antes de cada tarea.
> Idioma del proyecto: español (código, comentarios y docs). Tablas y columnas en snake_case.
> **Enfoque vigente (14/12/26):** instalación **local en Windows** en tres equipos (Juan, su compañero y el jefe). Cada uno descarga la app de GitHub y la conecta con la carpeta compartida de SharePoint/OneDrive. La base es **SQLite** local, sin servidor, por equipo. Se mantienen los archivos que el jefe (y Juan) ya actualizan: se suben a `PMC/Entrada` y **nunca se mueven ni borran**. Cada PC los ingesta por hash, acumula en su base y ejecuta. El motor del kit (`Calculo_PMC.js`) corre en Node, sin Excel. Una app Streamlit local reemplaza la edición de parámetros y la lectura de resultados. La base `datos_comerciales` (carga semanal propia de Juan) **no se usa** como fuente del PMC.

---

## 1. Qué es y qué buscamos

El **PMC** estima cuánto reponer, a qué proveedor y cuándo emitir cada OC. Hoy es `Modelo_PMC.xlsx` + `Actualizar_PMC.cmd` (PowerShell + Excel COM + `Calculo_PMC.js` vía cscript) en la PC del jefe, con hojas que él completa pegando exportes del sistema.

**Objetivo:**
1. **Misma entrada, menos trabajo.** El jefe sube los exportes tal como salen del sistema a una carpeta de OneDrive. No copia ni pega dentro del modelo.
2. **Carga automática, versionada y ACUMULATIVA** en una base del proyecto (`pmc.sqlite`), con validaciones y la fecha de corte de cada carga. Los exportes traen ventanas cortas (OC: 2 meses), pero la base conserva todo.
3. **Motor del kit sin Excel** (Node.js). La primera versión debe dar **los mismos números** que el Excel. Las mejoras de §4b se suman después, de a una y con tests.
4. **App Streamlit local:** parámetros (Meses de Stock, etc.), escenarios, calendario de OC, controles y export a Excel. Se abre con un acceso directo.

**Éxito =** con los mismos archivos y parámetros, el resultado coincide con el `Modelo_PMC.xlsx` actual. Después, el jefe opera el ciclo mensual (20 → 25 → emisiones del 1 al 31) sin abrir el modelo.

---

## 2. Alcance y códigos maestros

| Código | Local | Nombre en insumos | Tipo despacho |
|---|---|---|---|
| D07 | Aeroparque | AEP / "FMG AEP" | AEP (+2 días) |
| D10 | Mendoza | MDZ | Interior (+7) |
| D14 | Tucumán | TUC | Interior |
| D20 | Bariloche | BRC | Interior |
| D25 | Iguazú | IGR | Interior |
| D30 | Córdoba | CBA | Interior |
| D35 | Salta | SLA | Interior |
| BOD, B21 | Depósitos | — | — |

- **Fuera de alcance:** WEB y OC VDE (venta corporativa).
- **Rubros del forecast (11):** Bebidas, Comestibles, Cosmetica, Deportes, Electronica, Equipajes, Indumentaria, Jugueteria, Lentes, Perfumeria, Relojeria.
- Los nombres de local, rubro y proveedor **no son consistentes entre archivos** (ver §4). Todo cruce pasa por tablas de mapeo (`map_local`, `map_rubro`, `map_proveedor`). Nunca se cruza por texto libre.

---

## 3. Fuentes de datos: archivos que sube el jefe

**Paridad comprobada (11/12/26):** con `Modelo_PMC.xlsx` leído en Python (openpyxl, como lo hace `Actualizar_PMC.ps1`) y `Calculo_PMC.js` ejecutado en Node 22 (`require` → `calculate(input)`, ~4 s), las hojas PMC (474), DetalleOC (6.809), AjustePMC, Alertas (5.281), CoberturaCalc y Prioritarios salen **idénticas fila por fila**. La única diferencia es que el motor escribe sin tilde ("Transicion") y el libro tiene "Transición" → normalizar al comparar. Prueba en `poc/build.py` + `poc/run.js`.

**Carpeta de origen:** SharePoint de Juan (`PMC/`), cada usuario la agrega con "Agregar acceso directo a Mis archivos" y queda sincronizada local. La ruta local va en `.env` → `ONEDRIVE_PMC`. Las actualizaciones son **semanales** para stock, OC y ventas, y **a demanda** para forecast, FMG, KPI, Presupuesto, Plazos y Niveles FMG.

**Modelo multi-usuario (3 equipos: Juan, su compañero y el jefe).** Reemplaza la idea anterior de mover archivos a `Procesados/` o `Rechazados/`:
- Ningún equipo mueve ni borra archivos de `PMC/Entrada` — es el archivo histórico y la fuente de verdad. Tres PCs moviendo generarían conflictos de sincronización.
- Cada PC tiene su `data/pmc.sqlite` local y registra qué archivos ya procesó por **hash sha-256** + tipo en la tabla `carga`. Al abrir la app o tocar "Actualizar", procesa los que falten.
- Los rechazos se muestran en la app de cada uno y **no** se escriben en la carpeta compartida.
- Mismos archivos + misma lógica = la misma base en los tres equipos, y es reconstruible desde `PMC/Entrada`.
- Usuario de cada acción = `os.getlogin()` (sin login explícito).

**Lectura:** los exportes llegan en `.xls` o `.xlsx`. Usar **`python-calamine`** para ambos: lee incluso los `.xls` con OLE2 dañado (`Ventas Detalle`, que `xlrd` no abre). No hace falta LibreOffice. Los `.xls` del sistema no traen nombres de columna, así que se lee **por posición** y se valida la fila de encabezado esperada (ubicaciones o meses). Si la estructura cambia → el archivo se rechaza con un mensaje claro.

**Nombre de archivo = `<Tipo exacto> AAAA-MM-DD[ vN].(xls|xlsx)`.** Regex: `^(?P<tipo>.+?)\s+(?P<fecha>\d{4}-\d{2}-\d{2})(?:\s+v(?P<version>\d+))?\.(xls|xlsx)$`. Si hay varias versiones para la misma fecha, **gana la última** (mayor `v`; sin sufijo cuenta como v1). Sin fecha válida → rechazado. La guía para usuarios está en `docs/GUIA_NOMBRES_ARCHIVOS.md`; la pantalla Cargas la muestra.

| Tipo (prefijo del nombre) | Ejemplo | Alimenta |
|---|---|---|
| `Bod - Stock por estado de deposito PMC` | `… PMC 2026-12-09.xls` | **Stock** (fuente elegida) |
| `Stock PMC` | `Stock PMC 2026-12-09.xls` | Respaldo de stock + base de Productos |
| `Emitidos vs Entregado PMC` | `… PMC 2026-12-09.xls` | **Pendientes** + **OCEmitidas** |
| `Ventas PMC` | `Ventas PMC 2026-12-09.xlsx` | **Historial** + **VentasMes** |
| `Facturacion_y_unidades por local y rubro` | `… rubro 2026-12-09.xlsx` | **Forecast** |
| `FMG` | `FMG 2026-12-09.xlsx` | **FMG** (SKU y familias X por local) |
| `Niveles FMG` | `Niveles FMG 2026-12-09.xlsx` | Mínimos de exhibición FMG — ⏳ sin muestra todavía (los informa Sole) |
| `KPI Lead Time Ingresos DISA` | `… DISA 2026-12-09.xlsx` | Proveedores (plazos reales, en **días hábiles**) |
| `KPI Volumen Buffer` | `… Buffer 2026-12-09.xlsx` | Proveedores (días de verificación por punto de entrega) |
| `Presupuesto PMC` | `Presupuesto PMC 2026-12-09.xlsx` | **Presupuesto** (tope mensual por rubro). Plantilla propia: `Mes (AAAA-MM) · Rubro · Monto a costo`. El sistema completa Estado=CARGADO y Fecha de carga |
| `Plazos de Pago Proveedores` | `Plazos de Pago Proveedores 2026-12-09.xlsx` | **Proveedores** (Plazo y Forma de pago) — ⏳ sin muestra todavía; registro histórico de Juan, override en la app |

`Ventas Detalle ShopGallery - PMC` **no se usa**: son las mismas filas que `Ventas PMC.xlsx` más precio y costo. Si llega, se ignora con un aviso.

**Estructura por archivo (posición de columna, 0-based):**

| Archivo | Estructura | Reglas de carga |
|---|---|---|
| **Bod - Stock por estado** | Fila 2: filtros. **Fila 5: ubicaciones desde la col. 12** (`BOD, B21, D01, D06, D07, D09, D10, D13, D14, D16, D20, D25, D30, D31, D35, G30, WEB` — 17 ubicaciones, cols 12–28). Desde la fila 6: 0 rubro · 1 proveedor · 2 marca · 3 ref. prov. · 4 **SKU** · 5 cod_prov · 6 cod_marca · 7 descripción · 8 precio (texto `"165"`) · 9 costo entero (texto `"0"`) · 10 costo decimal (texto `",00"`) · 11 precio formateado (texto `"165,00"`) · 12+ cantidad por ubicación. Última fila "Suma" | **Fuente de stock elegida: la que muestra más stock** (BOD 252,7 k vs 173,9 k en Stock PMC; incluye todos los estados del depósito). Quedarse con BOD, B21, D07, D10, D14, D20, D25, D30, D35 — las otras 8 ubicaciones (D01/D06/D09/D13/D16/D31/G30/WEB) se ignoran. Valores negativos → 0 + alerta. Parámetro `fuente_stock` (`bod_estado` \| `stock_pmc`) para cambiarla sin tocar código. ⚠️ Puede incluir stock no disponible: mostrar en la app la diferencia contra Stock PMC |
| **Stock PMC** | Fila 0: ubicaciones desde la col. 10 (`BOD, B21, D07, D10, D14, D20, D25, D30, D35, WEB`). Cols. 0–9 igual que arriba | Se guarda igual (respaldo y control) |
| **Emitidos vs Entregado** | Desde la fila 5: 0 rubro · 1 proveedor · 2 **destino** · 3 **OC** · 4 SKU · 5 marca · 6 descripción · 7 **fecha de emisión (col. H)** · 8 **fecha de verificación (col. I)** · 9 costo · 10 cant. pedida · 11 cant. verificada · 12 pendiente · 13 stock. Descartar las filas "Total Orden N" y "Suma". **Fechas en formato texto `DD-MES-AAAA` con mes en español** (`02-OCT-2026`); el lector las parsea con mapa `{ENE:1,FEB:2,...,DIC:12}`. **Costos como texto** con coma decimal (`"165,00"`) | Ventana de **2 meses por fecha de emisión** → acumulación en §3.3 (regla de "no informada"). Destinos AEP, CORD, BARI, SLA, MEND, IGR, IGUA, TUC → `map_local`. Excluir WEB y VDE. La col. I solo vale si cant. verificada > 0 (en las no verificadas trae fechas viejas) |
| **Ventas PMC** | Fila 0: 13 meses `AAAAMM` de unidades (cols. 7–19) + 13 de importe (cols. 20–32). Desde la fila 1: 0 local · 1 rubro · 2 marca · 3 proveedor · 4 SKU · 5 descripción · 6 ref. proveedor. Última fila "Suma" | Excluir WEB. El último mes es **parcial** → VentasMes (local × rubro, al corte). Acumulación en §3.3 |
| **Forecast** | Hojas `Base de facturación` / `Base de unidades` desde **la fila 5** (fila 4 = header: Local · Modo · Rubro · Enero…Diciembre, 15 cols): 0 local (AEP/MDZ/TUC/BRC/IGR/COR/SLA) · 1 modo (COMPRA/CONSIGNA) · 2 rubro · 3–14 meses. El **año va en el nombre del archivo** (`Facturacion_y_unidades por local y rubro 2026-12-14.xlsx` + título "Facturación de origen 2027") | **Sumar Compra + Consignación** → 1 fila por rubro × local × mes. Apertura por modo queda `NULL` (el motor sin apertura es Fase 5). Control: Σ = hoja "Facturación por local". Dic-26 sale del Forecast del kit (migración) |
| **FMG / KPI** | Ver §3.2 | Reemplaza la versión anterior completa |

**Rubros excluidos del PMC:** "Regionales", "Sin Valor Comercial", "Servicio" (confirmado). Solo entran los 11 rubros del forecast.

**Hojas del kit que NO vienen de archivos → se editan en la app:** Configuracion, Rubros, Cobertura, MarcasSinReposicion, Esenciales, Lanzamientos, Acciones, PagoEspecial, y overrides de Proveedores (plazo y forma de pago). Valores iniciales = los del `Modelo_PMC.xlsx` actual (migración única). **Presupuesto** admite las dos: archivo `Presupuesto PMC` o alta en la app.

**Parámetros compartidos entre los 3 equipos (eventos append-only).** Reemplaza al `parametros.json` único: cada cambio se persiste como un **archivo de evento propio** en `PMC/Config/cambios/AAAAMMDD-HHMMSS_<usuario>_<uuid>.json` con shape `{tabla, accion: alta|baja|modificacion, clave, valores, usuario, timestamp}`. Como solo se agregan archivos y nunca se editan, OneDrive no genera conflictos. Cada PC aplica los eventos en orden de timestamp y guarda qué eventos ya aplicó; si dos cambios tocan la misma clave, gana el último. La app muestra el historial. Tablas afectadas: Cobertura (meses por rubro × proveedor), overrides de Proveedores, Lanzamientos, Acciones, PagoEspecial, Esenciales, MarcasSinReposicion, mínimos FMG (SKU y familia), Presupuesto y asignación SKU → familia X.

**Corridas:** se pueden ejecutar en cualquier momento, sin flujo de aprobación. Cada corrida queda guardada con sus parámetros y se puede marcar como "Referencia". Si más adelante se define una corrida oficial, se agrega.

**Productos (maestro del motor):** Stock (rubro, proveedor, marca, costo) ∪ Emitidos (SKU con OC sin stock) ∪ Ventas (SKU vendidos).
- Modalidad: costo 0 → Consignación, costo > 0 → Compra.
- **Activo** = stock > 0 o venta en los últimos 6 meses.
- Fecha alta = primer mes con venta o stock en la base.
- Peso SKU nuevo = editable.
- Conflictos entre archivos: manda el archivo de stock, y se reporta.

### 3.2 Detalle de insumos KPI y FMG
#### B. `FMG.xlsx` → **Prioritarios FMG** · `fmg` + `fmg_familia` + `fmg_familia_sku`
- **Qué es:** el listado de SKU de faltante de mercadería en góndola por local. Una hoja por local (`FMG AEP`, `MDZ`, `TUC`, `BRC`, `IGR`, `CBA`, `SLA`), con las columnas RUBRO, MARCA, CODIGO, DESCRIPCION. Entre 77 y 134 filas por local.
- **Uso:** regla 5 (Prioridades) y la salida `Prioritarios`.
- **Mínimos:** los informa Sole vía el archivo `Niveles FMG` (pendiente de muestra). Hasta tenerlo se cargan en la app por SKU × local, o por familia × local.
- **Familias X (~20% de las filas con `CODIGO = 'X'`):** "CARRY ON", "AUTOS HOTWHEELS", "Contigo MATTERHORN COLORES". No se excluyen más: se tratan como familias. El texto va a `fmg_familia(familia, local, minimo)`. La asignación de SKU se guarda en `fmg_familia_sku(familia, sku)` y se confirma desde la app (la app propone SKU candidatos matcheando marca/descripción contra el maestro). **Al armar la entrada del motor**, el mínimo de la familia se reparte entre sus SKU asignados por participación de venta de los últimos 3 meses (mayor resto, mínimo 1). Familia sin SKU asignados → alerta en Calidad de datos. Así no se toca el motor (Fase 5 opcional: que el motor trate la familia como una unidad).
- **Ojo:** rubros escritos distinto ("BEB DES", "BEB VIN", "PERUMERIA") → `map_rubro`. El rubro y la marca se toman del maestro por SKU; los del archivo son solo informativos.
- Tablas: `fmg(version, local, sku, es_generico, descripcion_generica, minimo)`, `fmg_familia(version, local, familia, minimo)`, `fmg_familia_sku(familia, sku, confirmado_por, confirmado_en)`.

#### C. `KPI_Lead_Time_Ingresos_DISA_2026.xlsx` → **Plazos por proveedor** · `lead_time_oc` + vista `v_lead_time_proveedor`
- **Qué es:** el registro de ingresos al depósito DISA. Una hoja por mes (Ene–Dic 26) y un resumen en `GRAFICOS`. Son **1.131 registros de 206 proveedores** (103 con 3 o más OC). Columnas: Proveedor, Rubro, OC, Unidades, SKU, Bultos, Fecha OC, Fecha solicitud de turno, Fecha de turno, Fecha carga portal.
- **Etapas (medianas 2026):** OC → solicitud de turno 4 días hábiles · solicitud → turno 3 · turno → carga en portal (verificación) 2 · **OC → ingreso: 10 días hábiles / 13 corridos** (p80 = 21 corridos, p90 = 31). Comestibles: 10 corridos (Havanna 6, Cachafaz 7, Gala 7, Chammas 12, Arcor 15).
- **Uso:** regla 3 (Destinos y plazos). Mediana por proveedor (si tiene ≥ `lead_time_min_oc = 3` OC) → mediana del rubro → `lead_time_default_habiles`. **Todo en días hábiles** (lunes a viernes, sin feriados). Guardar `plazo_habiles` y `verificacion_habiles` en `param_proveedor_cond`. Al armar la entrada del motor, convertir `corridos = ceil(habiles × 7 / 5)` (el motor trabaja en días corridos hasta la Fase 5, punto 3).
- **Ojo:**
  - La OC puede venir múltiple ("72742-72743", "73086-…-TST-GWP": 301 casos) → hacer explode para cruzar con `raw_ordenes` (Emitidos vs Entregado).
  - El proveedor viene en texto libre ("Juleriaque ", "PUIG (TFR)") → `map_proveedor` contra el maestro.
  - Hay diferencias negativas (errores de carga) → se excluyen y se reportan en Calidad de datos.
  - Usar la mediana de los **últimos 6–12 meses** con un N mínimo (parámetro `lead_time_min_oc`, default 3).
- Complemento: con las cargas semanales de Emitidos vs Entregado (fecha H → fecha I en OC verificadas) la base va acumulando su propio lead time. El KPI queda como fuente principal hasta tener historia suficiente.

#### D. `KPI_Volumen_Buffer_2026.xlsx` → **Punto de entrega, verificación y despacho** · `ingreso_buffer`, `envio_sucursal`
- **Qué es:** el KPI logístico de ahorro.
  - Hoja ` Ingresos`: 293 OC (nov-25 a dic-26) con fecha de ingreso, fecha de verificación, **ENTREGADO (AEP 219 / DISA 74)**, proveedor, OC, unidades, bultos y el ahorro en $.
  - Hojas `Envios Suc. <mes>`: unidades y bultos por local del interior, **aéreo vs terrestre**, más el ahorro.
- **Uso en el PMC:**
  1. **Días de verificación** según el punto de entrega: mediana de 2 días corridos en AEP y 3,5 en DISA. Reemplaza el "1 día" fijo.
  2. **Punto de entrega por proveedor** (entrega directa en AEP o vía DISA). Define si la OC suma al pool de AEP, que se puede reasignar a otros locales (regla 3), y qué plazo aplica.
  3. **Modo de despacho al interior** (aéreo/terrestre por local) → base para el parámetro `despacho_dias` por local en lugar de "+7" fijo.
- Los costos y el ahorro **no se usan** en el PMC.
- ⚠️ Los valores de envío están cargados como fórmulas de suma manual (`=550+123`). Importar los valores cacheados.

### 3.3 Acumulación histórica (la base guarda más que cada exporte)
Cada carga se registra en `carga` (archivo, hash, tipo, fecha_corte, version). Si un archivo con el mismo hash llega dos veces, la segunda se ignora. Toda carga es reproducible desde `PMC/Entrada/` (fuente de verdad); la base se puede reconstruir en cualquier equipo con `python -m ingest.rebuild`.

| Dato | Tabla | Clave | Regla al recibir una carga nueva |
|---|---|---|---|
| Stock | `stock_foto` | fecha_corte × ubicación × SKU × fuente | Se inserta la foto completa. El motor usa la última foto ≤ corte. Queda la historia de stock |
| OC | `oc_linea` | OC × SKU × destino | **Upsert:** si la línea viene en el archivo, se actualizan pedido, verificado, pendiente, fechas (H = emisión, I = verificación) y `ultima_carga_id`. Si es nueva, se inserta. **Regla "no informada":** sea C la fecha de corte del archivo y H_min la emisión más vieja que trae el archivo. Para cada `oc_linea` con emisión ∈ [H_min, C] que **no** vino en el archivo → `estado = no_informada` y alerta "¿anulada?" (no cuenta como cobertura hasta que alguien confirme en la app). Las líneas con emisión **anterior a H_min** conservan su último estado; si siguen pendientes después de `dias_oc_sin_novedad` (default 60) → alerta "OC para confirmar". Cambios de estado en `oc_linea_hist` |
| OC (semilla) | `oc_linea` | | Migración inicial con la hoja **Pendientes del kit** (2.985 renglones, incluye OC viejas que no entran en la ventana de 2 meses) y la fecha reestimada / "Confirmar" que tienen hoy |
| Ventas | `venta_mensual` | AAAAMM × local × SKU | Upsert: la carga más reciente pisa los meses que trae (el mes parcial se actualiza cada semana). Los meses que ya no vienen se conservan. Semilla: `Historico_PMC.csv` (dic-25 a nov-26) |
| Forecast | `forecast` | versión × mes × local × rubro | Versión nueva completa. El motor usa la última versión salvo que se elija otra |
| FMG / Niveles FMG | `fmg`, `fmg_familia`, `fmg_familia_sku` | versión | Versión nueva completa del listado (FMG). Los mínimos (Niveles FMG) se upsertan por SKU×local y por familia×local |
| Presupuesto | `presupuesto` | mes × rubro | Upsert: la última carga pisa el mes/rubro que trae |
| Plazos de Pago | `param_proveedor_cond` | proveedor | Upsert con `override_app=0` (el usuario puede sobrescribir desde la app con `override_app=1`) |
| KPI Lead Time | `lead_time_oc` | OC × proveedor | Upsert por OC |
| KPI Buffer | `ingreso_buffer`, `envio_sucursal` | OC / mes × local × modo | Upsert |

### 3.4 Equivalencias (tablas `map_*`, editables)
- **Local:** D07 = AEP = "AEP - Aeroparque" · D10 = MDZ = MEND · D14 = TUC · D20 = BRC = BARI · D25 = IGR = IGUA · D30 = CBA = COR = CORD · D35 = SLA. Depósitos: BOD, B21. Excluidos: WEB, VDE, D01, D06, D09, D13, D16, D31, G30.
- **Rubro:** nombres del forecast (sin tilde) ↔ Rubros del kit (con tilde: "Cosmética", "Juguetería"…) ↔ variantes de FMG/KPI ("BEB DES", "PERUMERIA", "Perfumes"…).
- **Proveedor:** razón social de Stock/Emitidos ↔ texto libre de los KPI (con fuzzy match + revisión manual).


### 3.5 Kit actual del jefe (referencia, NO replicar tal cual)
Carpeta `Kit_PMC_Actualizable_Controles`: `Modelo_PMC.xlsx` (33 hojas), `Actualizar_PMC.cmd` → `Actualizar_PMC.ps1` (abre Excel por COM, lee las hojas de entrada desde la fila 7, arma un JSON) → `Calculo_PMC.js` (motor JScript, ~660 líneas, corre con cscript) → escribe 16 hojas de salida. `Historico_PMC.csv`: Mes (serial Excel), Local, SKU, Unidades, Facturación. Son 150.600 filas, dic-25 a nov-26 (12 meses), 23.145 SKU.

**Equivalencia entre hojas de entrada y la nueva fuente:**
| Hoja Excel | Nueva fuente |
|---|---|
| Configuracion (Mes PMC, Corte, Inicio transición, días, tolerancias, umbrales) | `param` + selector de mes y corte en la app |
| Rubros (meses por defecto, emisiones base/máx, excepción Top 10) | `param` por rubro |
| Cobertura (meses por rubro × proveedor) | `param` nivel proveedor |
| Proveedores (días de entrega, días de verificación, plazo y forma de pago) | KPI Lead Time (archivo 7) + Buffer (archivo 8) + override en la app + `param_proveedor_cond` |
| Productos (SKU, rubro, proveedor, marca, modalidad, activo, costo, fecha alta, peso SKU nuevo) | Armado desde Stock PMC ∪ Emitidos ∪ Ventas (ver §3) + `peso_sku_nuevo` editable |
| Stock | `Stock PMC.xls` (archivo 1) |
| Pendientes (13 col.) | `Emitidos vs Entregado` (archivo 3, abiertas) + `param_oc_ajuste` en la app (fecha reestimada, "confirmar", cerrada) |
| OCEmitidas | `Emitidos vs Entregado` (emitidas en el mes, compra) |
| Forecast (base, ajustes absolutos o de share, apertura compra/consigna) | `forecast` + `forecast_ajuste`. **Sin apertura por modalidad** |
| VentasMes | `Ventas PMC.xlsx` (último mes parcial, por local × rubro) |
| Historial (CSV) | `Ventas PMC.xlsx` → `ventas_mensual_hist` (acumulada) + `Historico_PMC.csv` inicial |
| FMG / Esenciales (SKU, local, mínimo, desde, hasta) | `FMG.xlsx` (archivo 6) + mínimo en la app / `param_esenciales` |
| Lanzamientos / Acciones / PagoEspecial / MarcasSinReposicion / Presupuesto | Tablas editables desde la app |

**Estado de la corrida actual (mes PMC ene-27, corte 02/12/26, transición desde 17/12):**
- 474 líneas de PMC (262 del mes + 212 de transición).
- 5.281 alertas. Las principales: 2.103 "emisión requerida antes del inicio del tramo", 1.792 OC pendientes sin fecha, 1.164 desajustes entre unidades y $, 189 forecast sin conciliar.
- **FMG: 469 SKU × local, todos sin mínimo** → la parte FMG hoy no calcula compras.
- **Pendientes: 1.792 de 2.985 líneas marcadas "Confirmar antes de contar" sin fecha** → no cuentan como cobertura (riesgo de sobrecompra). Además, 376 líneas no encuentran el SKU o el destino.
- Productos: 12.483 de 25.589 SKU sin costo → "Sin clasificar", no se pueden pedir.
- Proveedores: 125 de 269 con plazo propio. El resto usa 8 días.
- Vacías: Presupuesto, OCEmitidas, VentasMes, Esenciales, Lanzamientos, Acciones, Cobertura y PagoEspecial. MarcasSinReposicion tiene 387 marcas, todas en "No".

## 4. Lógica del motor actual (extraída de `Calculo_PMC.js`)

Todas las fechas se cuentan en **días corridos**. `mes` = primer día del mes PMC, `fin` = último día del mes, `corte` = fecha de la foto.

**4.1 Forecast → demanda diaria por SKU × local**
1. Forecast por mes × local × rubro: unidades y $ base. Acepta un override absoluto o un % de share local. Si hay share, el resto se reparte entre los rubros libres en proporción a su base.
2. Seguimiento (si hay corte de ventas): esperado = forecast × días transcurridos / días del mes. Desvío = real / esperado − 1. Con `Aplicar ritmo` en Sí, desvío ≥ umbral y días ≥ mínimo, el forecast del mes se reemplaza por real × días del mes / días transcurridos.
3. Pesos históricos por SKU dentro de rubro × local: share de cada SKU en **el mismo mes del año anterior (peso 3)** + **los 3 últimos meses cerrados (peso 1 cada uno)**, normalizado.
4. Forecast rubro × local → marca, según la suma de pesos de los SKU de la marca. Los lanzamientos fijan unidades o share. Las acciones multiplican el peso por (1 + ajuste × fracción de días del mes). *El kit además divide por Compra/Consigna si la apertura está cargada → **en el nuevo sistema se elimina esa apertura**.*
5. Marca → SKU activos, por peso histórico (o `peso SKU nuevo` si no hay historia). Reparto con redondeo de mayor resto (las unidades son enteras y suman exacto).
6. Perfil diario uniforme dentro del mes, o ponderado por los días de promoción.

**4.2 OC pendientes → ingresos esperados**
- Una OC (id × proveedor) queda **cerrada** si algún renglón tiene recibido > 0 o `Cerrada` = Sí. El saldo no recibido se descarta. Abierta = cantidad pedida.
- Fecha de depósito = ingreso real ‖ ingreso reestimado ‖ emisión + plazo del proveedor.
- **No cuenta** si: tiene `Confirmar` = Sí sin reestimado, si no tiene fecha, o si la fecha es ≤ corte (demorada).
- Disponible = fecha de depósito + días de verificación del proveedor. Lo verificado y todavía no en stock entra en la fecha de verificación.
- Destino D07 = **pool central**, que se puede despachar a cualquier local. Destino interior = fijo a ese local (+ días de transporte).

**4.3 FMG / Esenciales (por SKU × local, solo con mínimo informado)**
- Simulación diaria desde el corte hasta el horizonte (fin de mes, o hasta fin del mes siguiente si llega antes con plazo + verificación + transporte). Se busca el primer día en que el stock < mínimo y el faltante máximo.
- Primero se cubre con **stock de depósitos (BOD + B21) y OC del pool central**, por orden de fecha → genera `Despachos`. Lo que falta se compra (motivo "FMG").

**4.4 Compra de cobertura (nivel compañía, no por local)**
- Stock proyectado al fin de mes = stock total compañía (7 locales + 2 depósitos) + ingresos ≤ fin − demanda entre corte+1 y fin.
- Objetivo = demanda desde fin+1 hasta `fin + Meses de cobertura` (meses por rubro, override por rubro × proveedor). Ejemplo: ene-27 con 2 meses → cubre feb y mar.
- Por grupo rubro × proveedor × modalidad: necesidad = Σ objetivo − Σ proyectado − Σ FMG. Se reparte entre SKU pedibles según su brecha individual (objetivo − proyectado − FMG).
- Pedible = tiene costo + activo + marca no bloqueada.
- **Fecha de necesidad** = primer día en que el stock compañía no alcanza la venta del día. Si no hay quiebre, es fin de mes.
- **Transición** (si inicio transición < mes): la compra "puente" es el faltante entre el inicio de la transición y el día en que llegaría una OC emitida el 1° del mes. Se emite en la fecha de inicio de transición.

**4.5 Calendario de emisiones**
- Fecha límite de OC = necesidad − plazo − verificación − transporte (AEP 2 / Interior 7; para compras de cobertura se toma el **máximo** entre los locales con demanda).
- Emisiones por rubro × proveedor: tope = máximo del rubro (o, si el rubro tiene "Excepción Top 10", base del rubro y 2 para las marcas Top 10 por $ de los últimos 12 meses). Máximo absoluto 4.
- Ventanas equiespaciadas desde max(mes, corte+1): con 3 emisiones en enero → días 1, 11 y 21. Cada necesidad va a la **última ventana ≤ fecha límite**. Si ya está vencida, va a la primera y genera la alerta "emisión antes del inicio".
- Línea PMC = mes | rubro | proveedor | marca | fecha de emisión | modalidad. Monto = Σ unidades × costo. Ingreso a depósito = emisión + plazo. Condiciones de pago: PagoEspecial (proveedor, marca, fecha) ‖ proveedor.

**4.6 Controles y salidas**
- `AjustePMC`: por mes × rubro, tope (Presupuesto con estado CARGADO) − emitido al corte (OCEmitidas de compra) = saldo. Compra sugerida vs saldo → ampliación sugerida.
- `BajaRotacion`: stock > 0 y (sin venta en 3 meses cerrados, o stock / venta promedio mensual > umbral de 6). Ordenada por stock valorizado.
- `Excedentes`: SKU × local con stock proyectado a fin de mes > demanda del horizonte.
- `ControlForecast`: Σ marcas vs rubro, con tolerancia de 1 unidad / $0,01.
- `Alertas`: maestro, forecast, OC, conciliación, precio, FMG, fechas.

## 4b. Reglas del nuevo motor: qué se mantiene y qué cambia

**Se mantiene (lógica probada del kit):** pesos históricos con estacionalidad (mismo mes del año anterior × 3 + últimos 3 meses × 1), reparto con mayor resto, reglas de cierre de OC, pool central AEP, FMG con asignación previa desde depósito, cobertura a nivel compañía, fecha de necesidad por simulación diaria, ventanas de emisión, compra puente de transición, AjustePMC, baja rotación, excedentes.

**Cambia (prioridad definida el 14/12):**
1. **Forecast sin apertura Compra/Consigna.** Se respeta solo rubro × local × mes. La modalidad sale del maestro. **[Fase 5, 1°]**
2. **Escenario "OC en Confirmar: contar / no contar"**. El motor actual **no las cuenta** (regla C1). La app expone el toggle para medir el impacto. **[Fase 5, 2°]**
3. **Plazos en días hábiles con feriados.** `plazo_habiles` y `verificacion_habiles` por proveedor (del KPI + historia propia). Hasta la Fase 5, al armar la entrada se convierten a corridos con `ceil(habiles × 7 / 5)` sin tocar el motor. Fase 5 toca el motor para que calcule fechas de OC e ingreso con calendario hábil real (tabla de feriados opcional). **[Fase 5, 3°]**
4. **Alertas accionables:** agrupadas y priorizadas (por ejemplo, "emisión vencida" ordenada por $ y fecha de quiebre), en lugar de 5.000 filas sueltas. **[Fase 5, 4°]**
5. **Sugerencia por local (postergada).** La cobertura se mantiene a nivel compañía (regla C2). Si el jefe la pide, se agrega. **[Fase 5, 5°]**
6. **Pesos históricos parametrizables** (`peso_mismo_mes_anio_ant` = 3, `meses_recientes` = 3). El histórico se acumula en `venta_mensual` sin el límite de 12–13 meses.
7. **OC pendientes:** fechas desde Emitidos vs Entregado + reestimadas en la app. "Confirmar" pasa a decisión explícita en la app. Nueva regla **"no informada"** por ventana de 2 meses por emisión (ver §3.3). Reporte de OC sin SKU o sin destino.
8. **Familias FMG (códigos X).** No se excluyen más: `fmg_familia` + `fmg_familia_sku`. La app sugiere SKU por marca/descripción y confirma un usuario. **Al armar la entrada del motor, el mínimo de la familia se reparte entre sus SKU por participación de venta 3m** (mayor resto, mínimo 1). Familia sin SKU → alerta. (Fase 5 opcional: el motor trata la familia como unidad.)
9. **Mínimos FMG** editables en la app por SKU × local y por familia × local. Sin mínimo → alerta en Calidad de datos. Fuente oficial = archivo `Niveles FMG` (pendiente).
10. **Tope mensual** por archivo `Presupuesto PMC` o alta en la app. Administración lo informa mes a mes.
11. Las reglas de Esenciales, Lanzamientos, Acciones, PagoEspecial y bloqueos se mantienen, editadas desde la app.
12. Compra = u + $ a costo. Consignación (costo 0) = u + fechas, $0. SKU sin costo → "Sin clasificar" + alerta.

## 5. Parámetros editables (tabla `param`, jerárquico)

Resolución: **SKU > marca > proveedor > rubro > total**. Todo cambio queda en `param_log`.

| Clave | Default | Nota |
|---|---|---|
| `meses_cobertura` | 2 | **Meses de Stock**, la variable principal del jefe |
| `ventana_mix_meses` | 12 | Histórico para el mix SKU |
| `ajuste_forecast_pct` | 0 | Por rubro, proveedor o marca |
| `lead_time_fuente` | `proveedor>rubro>default` | |
| `lead_time_default_habiles` | 6 | Días **hábiles** hasta el depósito (≈ 8 corridos con la fórmula) |
| `lead_time_min_oc` | 3 | N mínimo de OC para usar la mediana del proveedor |
| `lead_time_ventana_meses` | 12 | |
| `verificacion_habiles` | AEP 2 / DISA 3 | Fallback 1. Por punto de entrega |
| `despacho_dias` | AEP 2 / interior 7 | Días **corridos** por local (regla C6) |
| `max_emisiones` | Com 3 · Perf/Cos 2 · resto 1 | |
| `top10_emision_extra` | true | |
| `meses_inactividad` | 6 | |
| `baja_rot_meses_sin_venta` / `baja_rot_meses_inventario` | 3 / 6 | |
| `umbral_desvio` / `dias_min_seguimiento` | 15% / 7 | |
| `aplicar_ritmo_ventas` | false | |
| `dias_oc_sin_novedad` | 60 | Para disparar la alerta "OC para confirmar" en líneas fuera de la ventana de 2 meses |
| `fmg_familia_repartir_minimo` | true | Al armar entrada, reparte el mínimo de familia entre SKU asignados por venta 3m |

---

## 6. Arquitectura (local, Windows, 3 equipos)

```
Carpeta compartida (SharePoint sincronizado en cada PC con "Agregar acceso directo"):
  PMC/Entrada/                    ← todos los archivos que se suben, HISTORIAL INMUTABLE
                                    (nadie mueve ni borra; los rechazos se muestran en la app)
  PMC/Config/cambios/             ← eventos append-only de parámetros y listas
                                    AAAAMMDD-HHMMSS_<usuario>_<uuid>.json
   │ (ruta local en .env → ONEDRIVE_PMC)
   ▼
ingestor Python (al abrir la app, botón "Actualizar")
   para cada archivo nuevo (hash sha256 + tipo no vistos todavía por ESTA PC):
     detectar nombre (regex, última versión por fecha) → leer (python-calamine)
     → validar estructura → upsert en SQLite (§3.3) → registrar carga(hash, tipo, archivo, ...)
     para los tipos que NO vinieron, no se toca nada.
   luego aplica los eventos de PMC/Config/cambios/ que todavía no estén en `evento_aplicado`.
   ▼
armar_entrada.py: base + parámetros → JSON con la forma exacta de Actualizar_PMC.ps1
   convierte plazos hábiles → corridos (ceil × 7/5) · reparte mínimos de familias X por venta 3m
   (hojas → filas desde la fila 7, ancho fijo por hoja, fechas como serial Excel,
    Historial = [Mes, Local, SKU, Unidades, Facturacion])
   ▼
node engine/run_engine.js  (require('./Calculo_PMC.js') → calculate(input) → JSON)
   ▼
SQLite local: corrida + resultado (PMC, DetalleOC, AjustePMC, Prioritarios, Alertas, …)
   ▼
Streamlit (http://localhost:8501): Resumen · Calendario OC · Parámetros · Escenarios · Detalle SKU ·
   Prioritarios · Baja rotación · Seguimiento/Ajuste · Cargas · Calidad de datos · Export Excel
   cada edición escribe un archivo nuevo en PMC/Config/cambios/
```

**¿Por qué SQLite?** Los tres equipos instalan todo local: SQLite viene con Python, sin servidor ni contraseñas. El archivo `data/pmc.sqlite` es **reconstruible** desde `PMC/Entrada/` + `PMC/Config/cambios/` con `python -m pmc.ingest.rebuild`. Si una PC rompe la base, se regenera en minutos.

**Mismos datos en las 3 bases.** Fuente de verdad única = `PMC/Entrada/` + `PMC/Config/cambios/`. Cada evento es un archivo propio, por usuario y timestamp: OneDrive no genera conflictos. Si dos usuarios tocan la misma clave, gana el último timestamp. Toda ejecución es determinística dada la misma entrada.

**Requisitos en cada equipo:** Windows, acceso al SharePoint de Juan sincronizado, Python 3.12+, Node.js 20+ LTS, Git. **No** requiere Excel, PostgreSQL ni LibreOffice.

**Instalación (para el jefe):**
1. `git clone` del repo privado (o descarga del ZIP).
2. Doble clic en `instalar.cmd`. Verifica e instala Python y Node con `winget` si faltan, crea el `.venv`, instala `requirements.txt`, pide la ruta de OneDrive/PMC, escribe el `.env` y crea el acceso directo "PMC" en el escritorio.
3. Primera apertura: reconstruye la base desde `Procesados` y corre el PMC.
4. Actualizar la versión: `actualizar.cmd` (`git pull` + dependencias + migraciones).

**Estructura del repo:**
```
pmc-web/
├─ CLAUDE.md  README.md  CHANGELOG.md  requirements.txt  .env.example  .gitignore
├─ instalar.cmd  actualizar.cmd  abrir_pmc.cmd  (Fase 4)
├─ docs/  GUIA_NOMBRES_ARCHIVOS.md  DEFINICIONES_14-12.md  reglas.md
├─ pmc/
│  ├─ config.py  db.py (SQLite + migraciones)  schema/*.sql
│  ├─ ingest/   detectar.py (regex, versiones, dedupe por hash+tipo)
│  │           validar.py (shape por tipo)
│  │           lectores/{stock_bod,stock_pmc,emitidos,ventas,forecast,fmg,niveles_fmg,
│  │                     kpi_lead_time,kpi_buffer,presupuesto,plazos_pago}.py
│  │           cargar.py (upsert por tipo según §3.3)
│  │           ingestor.py (orquesta: detectar → validar → cargar)
│  │           eventos.py (aplica PMC/Config/cambios/ a la base)
│  │           rebuild.py (reconstruye desde Entrada + cambios)
│  ├─ engine/  Calculo_PMC.js (copia versionada del kit)  run_engine.js
│  │          armar_entrada.py (convierte hábiles→corridos, reparte mínimos de familia X)
│  │          guardar_salida.py
│  ├─ params/  lectura jerárquica + escritura con evento en Config/cambios/
│  ├─ pipeline/  correr_pmc.py
│  └─ export/  excel.py (Fase 3)
├─ app/  Inicio.py  pages/…   (Fase 3)
├─ migracion/  importar_modelo_actual.py  semilla_paridad.py
├─ scripts/  paridad.py  verificar_migracion.py
└─ tests/   (fixtures pequeños y anonimizados; nunca datos reales en el repo)
```

**GitHub:** repo **privado**. Sin datos ni `.env`. Releases con tag (`v0.1`, …) y `CHANGELOG.md` para que el jefe sepa qué cambió.

---

## 7. Fases

0. **Esqueleto + migración [HECHO, v0.1]:** repo, SQLite, `importar_modelo_actual.py` (parámetros, semilla de OC desde Pendientes, forecast dic-26, Historico_PMC.csv).
1. **Paridad base [HECHO, v0.2]:** `armar_entrada.py` + `run_engine.js` desde la base migrada → 12/12 bloques comparables idénticos al libro. `scripts/paridad.py` como test permanente.
2. **Ingestor y eventos de configuración:** detectar (regex con sufijo `v2`, dedupe por hash+tipo), lectores por tipo de archivo (incluidos los nuevos `Presupuesto PMC`, `Plazos de Pago Proveedores`, `Niveles FMG`), validación por shape, acumulación §3.3, regla OC "no informada", familias FMG (`fmg_familia*`), plazos en hábiles con conversión, aplicación de `PMC/Config/cambios/`, `rebuild.py`. Sin mover archivos de Entrada.
3. **App Streamlit local:** cargas y calidad de datos, parámetros (con alta/baja/modificación vía evento), corrida, resultados, escenarios (incluido OC a confirmar: contar/no contar), confirmación de familias X, export a Excel.
4. **Instalador y GitHub:** `instalar.cmd`, `actualizar.cmd`, README para los 3 usuarios, prueba de instalación en un equipo limpio.
5. **Mejoras del motor (§4b),** por prioridad: 1° Forecast sin apertura · 2° Escenario OC confirmar · 3° Plazos en hábiles con feriados · 4° Alertas priorizadas · 5° Sugerencia por local (postergada).

---

## 8. Convenciones para Claude Code
- Antes de escribir código en una fase, proponé un plan corto y esperá el OK.
- `Calculo_PMC.js` se modifica **solo en la Fase 5**, con un test que muestre el cambio esperado. Hasta entonces es una caja negra validada por paridad.
- Los archivos originales nunca se modifican: se leen, se archivan y se procesan copias.
- Toda regla nueva o ambigua va a `docs/reglas.md` con su origen (código del kit, doc, decisión del jefe).
- Tests con `pytest` (ingestor) y `node --test` (motor).
- Todo debe funcionar en Windows (rutas con `pathlib`, sin dependencias de Linux).
- Sin credenciales ni rutas personales en el código: todo por `.env`.
- No commitear datos reales.

---
## 9. Pendientes para completar

**Decisiones tomadas (11/12/26 y 14/12/26):**
- SharePoint de Juan como carpeta compartida; cada usuario la sincroniza con "Agregar acceso directo a Mis archivos".
- Archivos sueltos con `<Tipo exacto> AAAA-MM-DD[ vN].(xls|xlsx)`. Última versión gana por fecha.
- Nadie mueve ni borra en `PMC/Entrada`. Rechazos solo en la app de cada PC.
- Actualización semanal + a demanda.
- Acumulación en la base. OC con ventana de 2 meses **por fecha de emisión** → regla "no informada".
- Stock = el exporte con más stock (Bod por estado).
- Ventas = `Ventas PMC.xlsx`.
- Se excluyen Regionales, Sin Valor Comercial y Servicio.
- Se instala en los 3 equipos vía GitHub.
- H = fecha de emisión · I = fecha de verificación (col. I solo válida si cant. verificada > 0).
- Cobertura solo a nivel compañía (regla C2, sugerencia por local postergada).
- Plazos en días hábiles (C3). El motor sigue en corridos hasta la Fase 5, punto 3.
- Tope lo informa Administración (archivo `Presupuesto PMC` o alta en la app).
- Despacho: AEP 2 corridos, Interior 7 corridos (C6).
- Mínimos FMG los informa Sole (archivo `Niveles FMG`, pendiente de muestra).
- Familias X: `fmg_familia` + `fmg_familia_sku`, reparto por venta 3m al armar entrada (C7).
- 3 usuarios (Juan, compañero, jefe); usuario = `os.getlogin()`, sin login.
- Parámetros y listas vía eventos append-only en `PMC/Config/cambios/`. Sin `parametros.json`.
- Corridas: sin flujo de aprobación. Cada corrida se guarda y se puede marcar "Referencia".

**Por confirmar:**
1. **Muestra de `Plazos de Pago Proveedores`** (Juan): necesaria para cerrar el lector. Mientras tanto, interfaz lista con `TODO(columnas)`.
2. **Muestra de `Niveles FMG`** (Sole): idem.
3. **Plantilla `Presupuesto PMC`**: propuesta `Mes (AAAA-MM) · Rubro · Monto a costo`; a confirmar con Administración.
