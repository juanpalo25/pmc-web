"""Lector de `Ventas PMC`.

Soporta dos formatos:

**Histórico (33 cols) — carga inicial / semilla**
- Fila 0: 7 columnas vacías + 13 meses `AAAAMM` de unidades (cols 7-19) +
  13 meses `AAAAMM` de importe (cols 20-32).
- Fila 1+: datos — 0 local · 1 rubro · 2 marca · 3 proveedor · 4 SKU · 5 descripción ·
  6 ref.proveedor · 7-19 unidades por mes · 20-32 importe por mes.
- Última fila "Suma".

**Semanal (13 cols) — actualización corta del mes en curso**
- Fila 0: filtros tipo `Cod Srub:<Todo>`.
- Fila 2: cols 11-12 traen `Cantidad SUM` / `Importe SUM`.
- Fila 3: cols 11-12 traen el `AAAAMM` del mes (mismo valor en ambas).
  Puede extenderse a más pares (cantidad, importe) si en el futuro vinieran varios meses.
- Fila 4+: datos — 0 local · 1 rubro · 2 marca · 3 proveedor · 4 SKU · 5 descripción ·
  6 precio texto · 7 costo decimal texto · 8 precio entero · 9 costo entero · 10 ref.proveedor ·
  11 unidades · 12 importe.
- Última fila "Suma".

En ambos formatos el último mes es el del `fecha_corte` y se marca como `es_mes_parcial=1`.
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

    if _es_formato_historico(rows):
        return _leer_historico(rows, fecha_corte)
    if _es_formato_semanal(rows):
        return _leer_semanal(rows, fecha_corte)
    raise RechazoArchivo(
        "No se reconoce el formato de Ventas PMC. Esperaba el histórico "
        "(AAAAMM en fila 0 col 7) o el semanal (AAAAMM en fila 3 col 11)."
    )


# ---------------------------------------------------------------------------
# Detección
# ---------------------------------------------------------------------------


def _es_formato_historico(rows) -> bool:
    header = rows[0]
    if len(header) < 20:
        return False
    return _parse_aaaamm(header[7]) is not None


def _es_formato_semanal(rows) -> bool:
    if len(rows) < 5:
        return False
    fila3 = rows[3]
    if len(fila3) < 13:
        return False
    return _parse_aaaamm(fila3[11]) is not None and _parse_aaaamm(fila3[12]) is not None


# ---------------------------------------------------------------------------
# Formato histórico (33 cols)
# ---------------------------------------------------------------------------


def _leer_historico(rows, fecha_corte: dt.date) -> LecturaResultado:
    header = rows[0]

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

    warnings: list[str] = []
    if len(meses_v) < 13:
        meses_faltantes = [m for _, m in meses_u[len(meses_v):]]
        warnings.append(
            f"Faltan {13 - len(meses_v)} mes(es) de importe en el header: {meses_faltantes}. "
            "Para esos meses, importe = 0."
        )
    for i, ((_, a), (_, b)) in enumerate(zip(meses_u, meses_v)):
        if a != b:
            raise RechazoArchivo(f"Meses de unidades/importe no coinciden en idx {i}: {a} vs {b}")

    mes_parcial = aaaamm_de_fecha(fecha_corte)
    importe_col_por_mes = {m: c for c, m in meses_v}

    filas: list[dict] = []
    sin_sku = 0

    for r in rows[1:]:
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
            "formato": "historico",
            "meses": sorted({m for _, m in meses_u}),
            "mes_parcial": mes_parcial,
            "filas_leidas": len(filas),
            "skus_unicos": len({f["sku"] for f in filas}),
        },
    )


# ---------------------------------------------------------------------------
# Formato semanal (13 cols; N pares cantidad/importe desde col 11)
# ---------------------------------------------------------------------------

# Columnas de metadata (0-based) en el formato semanal.
_COL_LOCAL = 0
_COL_RUBRO = 1
_COL_MARCA = 2
_COL_PROVEEDOR = 3
_COL_SKU = 4
_COL_DESCRIPCION = 5
_COL_DATA_INI = 11
_DATA_ROW_INI = 4


def _leer_semanal(rows, fecha_corte: dt.date) -> LecturaResultado:
    fila3 = rows[3]

    # Pares (col_unidades, col_importe, aaaamm) desde col 11 en adelante.
    pares: list[tuple[int, int, int]] = []
    col = _COL_DATA_INI
    while col + 1 < len(fila3):
        aaaa_u = _parse_aaaamm(fila3[col])
        aaaa_v = _parse_aaaamm(fila3[col + 1])
        if aaaa_u is None or aaaa_v is None:
            break
        if aaaa_u != aaaa_v:
            raise RechazoArchivo(
                f"Fila 3, cols {col}/{col + 1}: unidades y importe apuntan a meses "
                f"distintos ({aaaa_u} vs {aaaa_v})"
            )
        pares.append((col, col + 1, aaaa_u))
        col += 2

    if not pares:
        raise RechazoArchivo(
            "No se pudo leer ningún mes AAAAMM en fila 3 desde la col 11."
        )

    mes_parcial = aaaamm_de_fecha(fecha_corte)
    filas: list[dict] = []
    warnings: list[str] = []
    sin_sku = 0

    for r in rows[_DATA_ROW_INI:]:
        local_txt = _s(r[_COL_LOCAL] if len(r) > _COL_LOCAL else "")
        if not local_txt or local_txt.lower().startswith("suma"):
            continue
        sku = _sku(r[_COL_SKU] if len(r) > _COL_SKU else "")
        if not sku:
            sin_sku += 1
            continue
        descripcion = _s(r[_COL_DESCRIPCION] if len(r) > _COL_DESCRIPCION else "")
        rubro_txt = _s(r[_COL_RUBRO] if len(r) > _COL_RUBRO else "")
        marca_txt = _s(r[_COL_MARCA] if len(r) > _COL_MARCA else "")
        proveedor_txt = _s(r[_COL_PROVEEDOR] if len(r) > _COL_PROVEEDOR else "")
        for col_u, col_v, aaaamm in pares:
            u = num_coma_decimal(r[col_u] if len(r) > col_u else "")
            v = num_coma_decimal(r[col_v] if len(r) > col_v else "")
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
                "rubro_txt": rubro_txt,
                "marca_txt": marca_txt,
                "proveedor_txt": proveedor_txt,
            })

    if sin_sku:
        warnings.append(f"{sin_sku} filas sin SKU - ignoradas")

    meses = sorted({m for _, _, m in pares})
    return LecturaResultado(
        tipo="ventas",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=sin_sku,
        resumen={
            "formato": "semanal",
            "meses": meses,
            "mes_parcial": mes_parcial,
            "filas_leidas": len(filas),
            "skus_unicos": len({f["sku"] for f in filas}),
        },
    )
