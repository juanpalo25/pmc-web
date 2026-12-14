# Definiciones 14/12/26 — integrar a CLAUDE.md antes de la Fase 2

> Decisiones de Juan y del jefe sobre los pendientes de §9. Lo que acá contradice al CLAUDE.md, **reemplaza** lo anterior.

## 1. Archivos de entrada

| Tema | Decisión | Impacto |
|---|---|---|
| Emitidos vs Entregado, cols. H e I | **H = fecha de emisión de la OC · I = fecha de verificación** (confirmado) | La col. I solo vale si cant. verificada > 0 |
| Ventana del exporte de OC | **2 meses por fecha de EMISIÓN** | Regla de "OC no informada" (abajo) |
| Nombres de archivo | Siempre `<Tipo exacto> AAAA-MM-DD.<xls/xlsx>` | Guía para usuarios en `docs/GUIA_NOMBRES_ARCHIVOS.md`. La app la muestra en la pantalla Cargas |

**Regla de OC no informada.** Al cargar un Emitidos con fecha de corte C, la ventana es [mín(fecha H del archivo), C]. Para cada línea de `oc_linea` con fecha de emisión dentro de esa ventana que **no** vino en el archivo, se pone `estado = no_informada` y se genera una alerta "¿anulada?". No cuenta como cobertura hasta que alguien la confirme en la app. Las líneas con emisión **anterior** a la ventana conservan su último estado. Si siguen pendientes después de `dias_oc_sin_novedad` (60), aparecen en "OC para confirmar".

### Archivos nuevos
| Tipo (prefijo) | Origen | Alimenta | Estado |
|---|---|---|---|
| `Presupuesto PMC` | Administración informa el tope de un mes para el otro (ej.: ahora el de enero) | Hoja **Presupuesto** del motor: Mes · Rubro · Monto a costo · Tipo · Estado · Fecha de carga · Motivo | **Plantilla a definir por nosotros:** `Mes (AAAA-MM) · Rubro · Monto a costo`. El resto lo completa el sistema: Estado = CARGADO, Fecha de carga = fecha del nombre. Se puede cargar por archivo **o** en la app |
| `Plazos de Pago Proveedores` | Registro histórico de Juan | **Proveedores** (Plazo de pago, Forma de pago) | ⏳ Falta el archivo de muestra. Es una referencia: los plazos pueden cambiar → override en la app y PagoEspecial |
| `Niveles FMG` | Sole (Niveles) informa los mínimos | Mínimo de exhibición de **FMG** (SKU o familia × local) | ⏳ Falta el archivo de muestra. Hasta tenerlo: mínimos editables en la app |

## 2. Operación con varios usuarios

- **Usuarios:** Juan, su compañero y el jefe. Los tres suben archivos y editan parámetros. No hace falta login: cada cambio se registra con el usuario de Windows (`os.getlogin()`).
- **Carpeta compartida:** OneDrive/SharePoint de Juan ([link](https://corpamerica-my.sharepoint.com/:f:/g/personal/jbascaran_shopgallery_com/cgrqQJdbSUXBQYCEN4F40QrFEgUDm0M7QBZz6mzvt3t6GmP7fw)). Cada usuario la agrega con **"Agregar acceso directo a Mis archivos"** para tenerla sincronizada en su PC. La ruta local va en `.env` → `ONEDRIVE_PMC`.
- **Cambio de diseño por haber 3 equipos** (reemplaza lo de mover archivos a Procesados/Rechazados):
  - **Ningún equipo mueve ni borra archivos de la carpeta compartida.** Tres PCs moviendo los mismos archivos generan conflictos de sincronización.
  - Estructura: `PMC/Entrada/` (todo lo que se sube queda ahí: es el archivo histórico y la fuente de verdad) y `PMC/Config/`.
  - Cada PC tiene su `data/pmc.sqlite` local. Registra qué archivos ya procesó (por **hash**) e ingesta los nuevos al abrir la app o con "Actualizar". Los rechazos se muestran en la app de cada uno y no se escriben en la carpeta.
  - Mismos archivos + misma lógica = la misma base en los tres equipos, y es reconstruible.
- **Parámetros y listas compartidas sin conflictos:** cada cambio se guarda como un **archivo de evento propio** en `PMC/Config/cambios/AAAAMMDD-HHMMSS_<usuario>_<uuid>.json` (`{tabla, accion: alta|baja|modificacion, clave, valores, usuario, timestamp}`).
  - Solo se agregan archivos y nunca se editan, así que OneDrive no genera conflictos.
  - Cada PC aplica los eventos en orden de timestamp. Si dos cambios tocan la misma clave, gana el último.
  - La app muestra el historial de quién cambió qué.
  - Reemplaza al `parametros.json` único.
- **Listas que se cargan desde la app** (siempre surgen casos nuevos): Lanzamientos, Acciones (promos), PagoEspecial, Esenciales, MarcasSinReposicion, Cobertura (meses por rubro × proveedor), overrides de Proveedores, mínimos FMG, Presupuesto. Todas con alta, baja y modificación, más importar y exportar a Excel con las columnas del kit.
- **Corridas:** se pueden ejecutar en cualquier momento, sin flujo de aprobación por ahora. Cada corrida queda guardada con sus parámetros y la opción de marcarla como "Referencia". Si más adelante se define una corrida oficial, se agrega.

## 3. Reglas de negocio

| # | Tema | Decisión | Fase |
|---|---|---|---|
| C1 | OC en "Confirmar antes de contar" | **No se cuentan** (comportamiento actual del kit). Se revisa más adelante | Escenario en Fase 5, punto 2 |
| C2 | Cobertura | **Solo a nivel compañía.** Sin sugerencia por local por ahora | — |
| C3 | Plazo del proveedor sin historial | **Mediana real del rubro**, en **días hábiles (lunes a viernes, sin feriados)**. Con historial: mediana del proveedor (mín. 3 OC), también en días hábiles | Ver nota |
| C4 | Tope | Lo informa Administración mes a mes → archivo `Presupuesto PMC` o carga en la app | Fase 2 / 3 |
| C5 | Plazo y forma de pago | Archivo histórico (pendiente) + override en la app + PagoEspecial | Fase 2 |
| C6 | Despacho | AEP = 2 días · **Interior = todos menos AEP y WEB** = 7 días. BOD y B21 son depósitos | — |
| C7 | Mínimos FMG y códigos X | Los mínimos los informa Sole (Niveles). Los códigos **X son familias**, descritas en la columna "Descripción" | Ver nota |
| C8 | Acceso | 3 usuarios (Juan, compañero, jefe) | — |
| D | Orden de mejoras (Fase 5) | 1) Forecast sin dividir Compra/Consignación · 2) Escenario de OC a confirmar · 3) Plazos reales · 4) Alertas priorizadas · 5) Sugerencia por local (postergada por C2) | Fase 5 |

**Nota C3 (días hábiles).** El motor del kit suma plazos en días **corridos**.
- **Fase 2:** guardar las medianas en días hábiles (`lead_time_habiles`) y, al armar la entrada del motor, convertirlas a corridos con `ceil(habiles × 7 / 5)`. Documentar la conversión. Sin tocar el motor.
- **Fase 5, punto 3:** cambiar el motor para que calcule las fechas de OC e ingreso con calendario hábil real (y una tabla de feriados opcional, vacía por ahora).

**Nota C7 (familias X).**
- **Fase 2:**
  - Tabla `fmg_familia` (familia = texto de "Descripción", local, mínimo) y tabla `fmg_familia_sku` (familia → SKU).
  - La app sugiere SKU candidatos por coincidencia de texto con la descripción, marca y rubro del maestro (ej.: "AUTOS HOTWHEELS" → SKU de marca Hot Wheels con "auto" en la descripción). Un usuario confirma la asignación.
- **Al armar la entrada del motor:** el mínimo de la familia se reparte entre sus SKU según su participación de venta de los últimos 3 meses (mayor resto, mínimo 1 si la familia lo admite). Así no se toca el motor. Una familia sin SKU asignados → alerta en Calidad de datos.
- **Fase 5 (opcional):** que el motor trate a la familia como una unidad (stock y mínimo agregados).

## 4. Pendientes que siguen abiertos
1. Archivo de muestra de **Plazos de Pago Proveedores** (Juan).
2. Archivo de muestra de **Niveles FMG** de Sole.
3. Confirmar la plantilla de **Presupuesto PMC** con Administración (propuesta: `Mes · Rubro · Monto a costo`).
