"""Catálogo de bloques de salida del motor: nombre, headers de columnas, orden.

Los headers están tomados de las filas 6 del `Modelo_PMC.xlsx` y del código de
`Calculo_PMC.js` para los bloques que no se escriben al libro (VentaLocal,
Excedentes). Son los mismos que el kit del jefe produce hoy.
"""
from __future__ import annotations

# tuple[nombre_externo, headers_cols]
# Los headers son los exactos del libro (con tildes donde corresponde).
BLOQUES: dict[str, list[str]] = {
    "PMC": [
        "Proveedor", "Marca", "Monto a costo", "Unidades",
        "Emisión estimada", "Ingreso depósito", "Plazo de pago", "Forma de pago",
        "Rubro", "Línea PMC", "Modalidad", "Tramo", "Criterio del plazo",
    ],
    "AjustePMC": [
        "Mes", "Rubro", "Aprobado", "Emitido", "Saldo",
        "Sugerido PMC", "Ampliación sugerida",
        "Unidades Compra", "Unidades Consignación", "Estado",
    ],
    "VentaMes": [
        "Mes", "Rubro", "Proveedor", "Marca",
        "Unidades", "Facturación", "Modalidad",
    ],
    "VentaFutura": [
        "Mes", "Rubro", "Proveedor", "Marca",
        "Unidades", "Facturación", "Modalidad",
    ],
    "VentaLocal": [
        "Mes", "Local", "Rubro", "Proveedor", "Marca",
        "Unidades", "Facturación",
        "Share unidades", "Share facturación", "Precio prom.", "Modalidad",
    ],
    "ControlForecast": [
        "Mes", "Local", "Rubro",
        "Base unidades", "Suma marcas unidades", "Diff unidades",
        "Base facturación", "Suma marcas facturación", "Diff facturación",
        "Estado",
    ],
    "CoberturaCalc": [
        "Rubro", "Proveedor", "Modalidad",
        "Objetivo", "Proyectado", "FMG", "Faltante", "Meses cobertura",
    ],
    "FMGCalc": [
        "SKU", "Marca", "Local", "Quiebre", "Faltante máximo",
        "Mínimo", "Fecha necesidad", "Fecha límite OC", "Ingreso",
        "Estado",
    ],
    "Despachos": [
        "Origen", "SKU", "Destino", "Unidades", "Fecha despacho",
        "Fecha arribo", "Fecha necesidad", "Motivo",
    ],
    "IngresosCalc": [
        "OC", "SKU", "Destino", "Pedido", "Recibido", "Físico",
        "Saldo descartado", "Pendiente", "Fecha depósito",
        "Fecha disponible", "Estado",
    ],
    "Excedentes": [
        "Rubro", "Proveedor", "Marca", "SKU", "Local",
        "Stock proyectado", "Demanda horizonte", "Excedente",
    ],
    "DetalleOC": [
        "ID PMC", "SKU", "Rubro", "Proveedor", "Marca",
        "Motivo", "Local", "Unidades", "Costo",
        "Fecha pico", "Fecha límite", "Fecha emisión", "Fecha depósito",
        "Fecha disponible", "Modalidad",
    ],
    "Alertas": [
        "Tema", "Referencia", "Detalle",
    ],
    "Seguimiento": [
        "Mes", "Local", "Rubro",
        "Esperado unidades", "Real unidades", "Desvío unidades",
        "Esperado facturación", "Real facturación", "Desvío facturación",
        "Días transcurridos", "Días del mes", "Estado",
    ],
    "Prioritarios": [
        "SKU", "Marca", "Local", "Fuente",
        "Mínimo", "Stock local", "Físico pool", "Faltante calculado",
        "Fecha quiebre", "Estado",
    ],
    "BajaRotacion": [
        "SKU", "Marca", "Proveedor", "Rubro", "Modalidad",
        "Stock total", "Venta 3m", "Cobertura (meses)",
        "Stock valorizado", "Causa", "Acción sugerida",
    ],
}

# Orden en el que se pintan y exportan.
ORDEN_BLOQUES = list(BLOQUES.keys())
