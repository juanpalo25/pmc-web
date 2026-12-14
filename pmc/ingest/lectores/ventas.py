"""Lector de `Ventas PMC`.

Estructura confirmada:
- Fila 0: 7 columnas vacías + 13 meses `AAAAMM` como string de unidades (cols 7-19) +
  13 meses `AAAAMM` de importe (cols 20-32).
- Fila 1+: datos — 0 local · 1 rubro · 2 marca · 3 proveedor · 4 **SKU** · 5 descripción ·
  6 ref.proveedor · 7-19 unidades por mes · 20-32 importe por mes.
- El **último mes** es el mes del `fecha_corte` y suele venir **parcial** → `es_mes_parcial=1`.
- Última fila "Suma".
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import LecturaResultado, RechazoArchivo, abrir_libro, num_coma_decimal, aaaamm_de_fecha, _s, _sku


def _parse_aaaamm(txt) -> int | None:
    s = _s(txt)
    if not s.isdigit() or len(s) != 6:
        return None
    try:
        aaaa, mm = int(s[:4]), int(s[4:])
    except ValueError:
        return None
    if not (1 <= mm <= 12):
        return None
    return aaaa * 100 + mm


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    nombres = wb.sheet_names
    if not nombres:
        raise RechazoArchivo("El archivo no tiene hojas")
    rows = wb.get_sheet_by_name(nombres[0]).to_python()
    if len(rows) < 2:
        raise RechazoArchivo("Hoja vacía")

    header = rows[0]
    # Estructura esperada: 7 cols de metadata + 13 meses de unidades + 13 meses de importe = 33.
    # En la práctica el archivo puede llegar con un mes de importe faltante (visto en la muestra).
    if len(header) < 20:
        raise RechazoArchivo(
            f"Se esperaban al menos 20 columnas (7 metadata + 13 meses de unidades), hay {len(header)}"
        )

    meses_u: list[tuple[int, int]] = []  # (col, aaaamm)
    meses_v: list[tuple[int, int]] = []
    for col in range(7, 20):
        aaaamm = _parse_aaaamm(header[col])
        if aaaamm is None:
            raise RechazoArchivo(
                f"Col {col} (unidades): esperaba AAAAMM, hay {header[col]!r}"
            )
        meses_u.append((col, aaaamm))
    for col in range(20, min(33, len(header))):
        aaaamm = _parse_aaaamm(header[col])
        if aaaamm is None:
            raise RechazoArchivo(
                f"Col {col} (importe): esperaba AAAAMM, hay {header[col]!r}"
            )
        meses_v.append((col, aaaamm))

    warn_cab = []
    if len(meses_v) < 13:
        meses_faltantes = [m for _, m in meses_u[len(meses_v):]]
        warn_cab.append(
            f"Faltan {13 - len(meses_v)} mes(es) de importe en el header: {meses_faltantes}. "
            "Para esos meses, importe = 0."
        )
    # Los primeros len(meses_v) meses deben coincidir.
    for i, ((_, a), (_, b)) in enumerate(zip(meses_u, meses_v)):
        if a != b:
            raise RechazoArchivo(f"Meses de unidades/importe no coinciden en idx {i}: {a} vs {b}")

    mes_parcial = aaaamm_de_fecha(fecha_corte)
    importe_col_por_mes = {m: c for c, m in meses_v}  # mes puede no estar si faltó la col

    filas: list[dict] = []
    warnings: list[str] = list(warn_cab)
    sin_sku = 0

    for i, r in enumerate(rows[1:], start=1):
        local_txt = _s(r[0] if len(r) > 0 else "")
        if not local_txt or local_txt.lower().startswith("suma"):
            continue
        sku = _sku(r[4] if len(r) > 4 else "")
        if not sku:
            sin_sku += 1
            continue
        descripcion = _s(r[5] if len(r) > 5 else "")
        for col, aaaamm in meses_u:
            u = num_coma_decimal(r[col] if len(r) > col else "")
            col_v = importe_col_por_mes.get(aaaamm)
            v = num_coma_decimal(r[col_v] if (col_v is not None and len(r) > col_v) else "")
            if (u is None or u == 0) and (v is None or v == 0):
                continue
            filas.append({
                "aaaamm": aaaamm,
                "local_txt": local_txt,
                "sku": sku,
                "unidades": u or 0.0,
                "facturacion": v or 0.0,
                "es_mes_parcial": 1 if aaaamm == mes_parcial else 0,
                "descripcion": descripcion,
                "rubro_txt": _s(r[1] if len(r) > 1 else ""),
                "marca_txt": _s(r[2] if len(r) > 2 else ""),
                "proveedor_txt": _s(r[3] if len(r) > 3 else ""),
            })

    if sin_sku:
        warnings.append(f"{sin_sku} filas sin SKU - ignoradas")

    return LecturaResultado(
        tipo="ventas",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=sin_sku,
        resumen={
            "meses": sorted({m for _, m in meses_u}),
            "mes_parcial": mes_parcial,
            "filas_leidas": len(filas),
            "skus_unicos": len({f["sku"] for f in filas}),
        },
    )
