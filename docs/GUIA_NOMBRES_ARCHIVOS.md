# Cómo nombrar los archivos del PMC

Subí los archivos a la carpeta compartida **PMC/Entrada** de OneDrive. La app reconoce cada archivo **por el nombre**. Si el nombre no respeta el formato, el archivo se rechaza y la app avisa el motivo.

## Formato

```
<Tipo exacto> AAAA-MM-DD.xlsx     (o .xls)
```

- **Tipo exacto:** copialo de la tabla de abajo, con mayúsculas, guiones y espacios iguales.
- **Un espacio** entre el tipo y la fecha.
- **Fecha = fecha de corte** del dato (el día en que lo sacaste del sistema), en formato año-mes-día con guiones.
- Se aceptan `.xls` y `.xlsx`.

## Tipos de archivo

| Tipo exacto | Qué es | Cada cuánto | Ejemplo de nombre |
|---|---|---|---|
| `Bod - Stock por estado de deposito PMC` | Stock por ubicación, todos los estados (**fuente del motor**) | Semanal | `Bod - Stock por estado de deposito PMC 2026-12-14.xls` |
| `Stock PMC` *(opcional)* | Stock disponible por ubicación. Se usa solo para comparar contra Bod en Calidad; si no lo subís, nada falla. | Semanal | `Stock PMC 2026-12-14.xls` |
| `Emitidos vs Entregado PMC` | OC emitidas de los últimos 2 meses (por fecha de emisión) | Semanal | `Emitidos vs Entregado PMC 2026-12-14.xls` |
| `Ventas PMC` | Ventas mensuales por SKU y local (13 meses) | Semanal | `Ventas PMC 2026-12-14.xlsx` |
| `Facturacion_y_unidades por local y rubro` | Forecast de venta (presupuesto) | Cuando cambia | `Facturacion_y_unidades por local y rubro 2026-12-14.xlsx` |
| `FMG` | Lista de productos FMG por local | Cuando cambia | `FMG 2026-12-14.xlsx` |
| `Niveles FMG` | Mínimos de exhibición (los informa Sole) | Cuando cambia | `Niveles FMG 2026-12-14.xlsx` |
| `KPI Lead Time Ingresos DISA` | Registro de ingresos y plazos | Cuando cambia | `KPI Lead Time Ingresos DISA 2026-12-14.xlsx` |
| `KPI Volumen Buffer` | Entregas AEP/DISA y verificación | Cuando cambia | `KPI Volumen Buffer 2026-12-14.xlsx` |
| `Presupuesto PMC` | Tope de compra informado por Administración | Mensual | `Presupuesto PMC 2026-12-14.xlsx` |
| `Plazos de Pago Proveedores` | Plazos y formas de pago por proveedor | Cuando cambia | `Plazos de Pago Proveedores 2026-12-14.xlsx` |

## Reglas
1. **No renombres, muevas ni borres** archivos que ya están en la carpeta: son el historial del sistema.
2. Si te equivocaste en un archivo, **subí uno nuevo** con la fecha correcta. Si la fecha es la misma, agregá `v2` antes de la extensión: `Stock PMC 2026-12-14 v2.xls`. Siempre gana la última versión subida para esa fecha.
3. No cambies las columnas del exporte del sistema. Si el sistema cambia el formato, avisá: el archivo se va a rechazar hasta adaptar el lector.
4. Los archivos con otro nombre (por ejemplo `Ventas Detalle ShopGallery - PMC`) se ignoran.

## Errores comunes
| ❌ Mal | ✅ Bien |
|---|---|
| `Stock PMC 14-12-2026.xls` | `Stock PMC 2026-12-14.xls` |
| `StockPMC 2026-12-14.xls` | `Stock PMC 2026-12-14.xls` |
| `Stock PMC_2026-12-14.xls` | `Stock PMC 2026-12-14.xls` |
| `Stock PMC.xls` (sin fecha) | `Stock PMC 2026-12-14.xls` |
