"""Lector de `Stock PMC` (control contra Bod por estado).

Estructura (CLAUDE.md §3):
- Fila 0: header con las ubicaciones desde la col. 10 (`BOD, B21, D07, D10, D14, D20, D25, D30, D35, WEB`).
- Fila 1+: datos — 0 rubro · 1 proveedor · 2 marca · 3 ref.prov · 4 **SKU** · 5 cod_prov ·
  6 cod_marca · 7 descripción · 8 precio · 9 **costo** · 10+ cantidad por ubicación.
- Última fila "Suma".
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import LecturaResultado, RechazoArchivo, abrir_libro, num_coma_decimal, _s, _sku

UBICACIONES_UTILES = {"BOD", "B21", "D07", "D10", "D14", "D20", "D25", "D30", "D35"}


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    nombres = wb.sheet_names
    if not nombres:
        raise RechazoArchivo("El archivo no tiene hojas")
    rows = wb.get_sheet_by_name(nombres[0]).to_python()
    if not rows or len(rows) < 2:
        raise RechazoArchivo("Hoja vacía")

    header = rows[0]
    # Mapa idx_col -> ubicacion. Solo las que estén en UBICACIONES_UTILES.
    ubi_por_col: dict[int, str] = {}
    for i, c in enumerate(header):
        u = _s(c)
        if u and u in UBICACIONES_UTILES:
            ubi_por_col[i] = u
    if not ubi_por_col:
        raise RechazoArchivo(
            "No se encontraron ubicaciones conocidas en la fila 0 "
            f"(esperaba una o más de {sorted(UBICACIONES_UTILES)})"
        )

    filas: list[dict] = []
    warnings: list[str] = []
    rechazadas = 0
    negativos = 0

    for i, r in enumerate(rows[1:], start=1):
        sku = _sku(r[4] if len(r) > 4 else "")
        if not sku or sku.lower() == "suma":
            continue
        descripcion = _s(r[7] if len(r) > 7 else "")
        costo = num_coma_decimal(r[9] if len(r) > 9 else "")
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
                "rubro_txt": _s(r[0] if len(r) > 0 else ""),
                "proveedor_txt": _s(r[1] if len(r) > 1 else ""),
                "marca_txt": _s(r[2] if len(r) > 2 else ""),
            })

    if negativos:
        warnings.append(f"{negativos} celdas de stock negativas → tratadas como 0")

    return LecturaResultado(
        tipo="stock_pmc",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=rechazadas,
        resumen={
            "ubicaciones": sorted(set(ubi_por_col.values())),
            "filas_leidas": len(filas),
            "skus_unicos": len({f["sku"] for f in filas}),
        },
    )
