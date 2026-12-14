"""Lector de `Bod - Stock por estado de deposito PMC` (fuente principal de stock).

Estructura confirmada contra la muestra:
- Fila 0: título y fecha del reporte (ignorar).
- Fila 2: línea de filtros ("Estado:<Todo>", ...).
- Fila 4: cabecera "Cantidad" repetida por cada ubicación (ignorar).
- Fila 5: 17 ubicaciones desde la col. 12 (`BOD, B21, D01, D06, D07, D09, D10, D13, D14,
  D16, D20, D25, D30, D31, D35, G30, WEB`). Nos quedamos con 9 (las útiles).
- Fila 6+: datos — 0 rubro · 1 proveedor · 2 marca · 3 ref.prov · 4 **SKU** · 5 cod_prov ·
  6 cod_marca · 7 descripción · 8 precio (txt) · 9 costo entero (txt) · 10 costo decimal (txt) ·
  11 precio formateado (`"165,00"`) · 12+ cantidad por ubicación.
- Última fila con `rubro == "Suma"` → ignorar.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import LecturaResultado, RechazoArchivo, abrir_libro, num_coma_decimal, _s, _sku

UBICACIONES_UTILES = {"BOD", "B21", "D07", "D10", "D14", "D20", "D25", "D30", "D35"}

FILA_UBICACIONES = 5
FILA_PRIMER_DATO = 6
COL_INICIO_UBI = 12


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    nombres = wb.sheet_names
    if not nombres:
        raise RechazoArchivo("El archivo no tiene hojas")
    rows = wb.get_sheet_by_name(nombres[0]).to_python()

    if len(rows) <= FILA_PRIMER_DATO:
        raise RechazoArchivo("Hoja con menos filas de las esperadas")

    header = rows[FILA_UBICACIONES]
    ubi_por_col: dict[int, str] = {}
    for i in range(COL_INICIO_UBI, len(header)):
        u = _s(header[i])
        if u and u in UBICACIONES_UTILES:
            ubi_por_col[i] = u
    if not ubi_por_col:
        raise RechazoArchivo(
            f"Fila {FILA_UBICACIONES+1} no contiene ubicaciones conocidas en col >= {COL_INICIO_UBI}. "
            f"Contenido: {header[COL_INICIO_UBI:COL_INICIO_UBI+10]}"
        )

    filas: list[dict] = []
    warnings: list[str] = []
    negativos = 0
    sin_sku = 0

    for i, r in enumerate(rows[FILA_PRIMER_DATO:], start=FILA_PRIMER_DATO):
        rubro_txt = _s(r[0] if len(r) > 0 else "")
        if not rubro_txt or rubro_txt.lower().startswith("suma"):
            continue
        sku = _sku(r[4] if len(r) > 4 else "")
        if not sku:
            sin_sku += 1
            continue
        descripcion = _s(r[7] if len(r) > 7 else "")
        # Costo: la col 9 trae la parte entera, la 10 el ",00". Combinamos.
        costo_i = _s(r[9] if len(r) > 9 else "")
        costo_d = _s(r[10] if len(r) > 10 else "")
        costo = num_coma_decimal(costo_i + costo_d) if (costo_i or costo_d) else None

        for col, ubi in ubi_por_col.items():
            cant = num_coma_decimal(r[col] if len(r) > col else "")
            if cant is None or cant == 0:
                continue
            if cant < 0:
                negativos += 1
                cant = 0.0
            filas.append({
                "sku": sku,
                "ubicacion": ubi,
                "cantidad": cant,
                "costo": costo,
                "descripcion": descripcion,
                "rubro_txt": rubro_txt,
                "proveedor_txt": _s(r[1] if len(r) > 1 else ""),
                "marca_txt": _s(r[2] if len(r) > 2 else ""),
            })

    if negativos:
        warnings.append(f"{negativos} celdas de stock negativas - tratadas como 0")
    if sin_sku:
        warnings.append(f"{sin_sku} filas sin SKU - ignoradas")

    return LecturaResultado(
        tipo="stock_bod",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=sin_sku,
        resumen={
            "ubicaciones": sorted(set(ubi_por_col.values())),
            "filas_leidas": len(filas),
            "skus_unicos": len({f["sku"] for f in filas}),
        },
    )
