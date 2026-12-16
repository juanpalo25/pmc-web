"""Estilo del .xlsx exportado.

Diseño minimalista inspirado en el libro del kit:
- Header con fondo azul oscuro y texto blanco.
- Freeze de fila 1, autofilter, zebra en filas pares.
- Formato numérico según el nombre de la columna (moneda, entero, fecha,
  decimal). La detección es por palabras clave sobre el header, así que si en
  el futuro cambia `pmc/app/bloques.py`, el estilo se adapta solo.
"""
from __future__ import annotations

from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet


AZUL = "1F4E78"
GRIS_ZEBRA = "F5F7FA"

FORMATO_MONEDA = '"$"#,##0'
FORMATO_ENTERO = '#,##0'
FORMATO_FECHA = 'DD/MM/YYYY'
FORMATO_DECIMAL = '#,##0.00'

# Primer match gana. Orden importa: "Fecha" primero para que no caiga en el
# bucket de moneda por la palabra "Fecha pico" (aunque no existe hoy).
_REGLAS: list[tuple[tuple[str, ...], str]] = [
    # Fechas: cualquier columna con "Fecha", más las que son fechas pero no lo dicen.
    (("Fecha", "Emisión", "Ingreso"), FORMATO_FECHA),
    (("Share", "Desvío"), FORMATO_DECIMAL),
    (("Monto", "Facturación", "Costo", "valorizado", "Ampliación",
      "Aprobado", "Emitido", "Saldo", "Sugerido", "Precio"), FORMATO_MONEDA),
    (("Unidades", "unidades", "Stock", "Pedido", "Recibido", "Pendiente",
      "Faltante", "Físico", "físico", "Mínimo", "Días", "Diff",
      "Cobertura", "Venta 3m", "Real", "Esperado"), FORMATO_ENTERO),
]

HEADER_FILL = PatternFill("solid", fgColor=AZUL)
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)
ZEBRA_FILL = PatternFill("solid", fgColor=GRIS_ZEBRA)
WRAP_TOP = Alignment(wrap_text=True, vertical="top")

_CAMPOS_FECHA_RESUMEN = {"fecha_corte", "inicio", "fin"}


def _formato_para(header: str) -> str | None:
    for palabras, fmt in _REGLAS:
        for p in palabras:
            if p in header:
                return fmt
    return None


def aplicar_estilo_hoja(ws: Worksheet, headers: list[str], n_filas: int) -> None:
    """Aplica header, freeze, autofilter, formatos y zebra a una hoja de datos."""
    n_cols = len(headers)
    if n_cols == 0:
        return

    # Header row
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=c)
        cell.value = h
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = HEADER_ALIGN
    ws.row_dimensions[1].height = 28

    # Freeze + autofilter
    ws.freeze_panes = "A2"
    ultima_col = get_column_letter(n_cols)
    if n_filas > 0:
        ws.auto_filter.ref = f"A1:{ultima_col}{n_filas + 1}"
    else:
        ws.auto_filter.ref = f"A1:{ultima_col}1"

    # Formato numérico por columna
    formatos = [_formato_para(h) for h in headers]
    for c, fmt in enumerate(formatos, start=1):
        if fmt is None:
            continue
        for r in range(2, n_filas + 2):
            ws.cell(row=r, column=c).number_format = fmt

    # Zebra: filas pares (contando desde la fila 2 = primer dato)
    for r in range(3, n_filas + 2, 2):
        for c in range(1, n_cols + 1):
            ws.cell(row=r, column=c).fill = ZEBRA_FILL

    # Anchos: miro header + hasta 200 primeras filas para estimar.
    for c in range(1, n_cols + 1):
        letra = get_column_letter(c)
        ancho = max(10, len(headers[c - 1]) + 2)
        for r in range(2, min(n_filas + 2, 202)):
            v = ws.cell(row=r, column=c).value
            if v is None:
                continue
            ancho = max(ancho, min(40, len(str(v)) + 2))
        ws.column_dimensions[letra].width = ancho

    # Wrap en "Detalle" (Alertas): texto largo.
    if "Detalle" in headers:
        col_idx = headers.index("Detalle") + 1
        letra = get_column_letter(col_idx)
        ws.column_dimensions[letra].width = 60
        for r in range(2, n_filas + 2):
            ws.cell(row=r, column=col_idx).alignment = WRAP_TOP


def aplicar_estilo_resumen(ws: Worksheet) -> None:
    """Estilo para la hoja Resumen: header azul, campo en negrita, fechas formateadas."""
    for c in (1, 2):
        cell = ws.cell(row=1, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = HEADER_ALIGN
    ws.row_dimensions[1].height = 24

    for r in range(2, ws.max_row + 1):
        ws.cell(row=r, column=1).font = Font(bold=True)
        campo = ws.cell(row=r, column=1).value
        if isinstance(campo, str) and campo in _CAMPOS_FECHA_RESUMEN:
            ws.cell(row=r, column=2).number_format = FORMATO_FECHA

    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 32
    ws.freeze_panes = "A2"
