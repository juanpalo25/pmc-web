"""Lector de `Presupuesto PMC`.

Plantilla propuesta (CLAUDE.md §3 tabla, 14/12/26):
- Fila 0: header `Mes (AAAA-MM) · Rubro · Monto a costo` (o variantes con tildes).
- Fila 1+: datos.
- El sistema completa `Estado = CARGADO` y `Fecha de carga = fecha del nombre`.

Si llega una variante distinta de plantilla, se rechaza con un mensaje claro.
Como todavía no hay muestra real (Administración), el lector es defensivo: admite
columnas en cualquier orden siempre que el header las nombre.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import LecturaResultado, RechazoArchivo, abrir_libro, num_coma_decimal, _s

# Nombres aceptados por columna (normalizados a lower sin tildes).
NOMBRES_MES = {"mes", "ano mes", "aaaamm", "aaaa mm", "mes aaaa mm"}
NOMBRES_RUBRO = {"rubro"}
NOMBRES_MONTO = {"monto", "monto a costo", "monto costo", "importe"}

_SIN_ACENTO = str.maketrans("áéíóúÁÉÍÓÚñÑ", "aeiouAEIOUnN")


def _norm(s: str) -> str:
    return _s(s).translate(_SIN_ACENTO).lower().strip()


def _parse_mes(txt) -> int | None:
    """Acepta '2027-01', '2027-1', '202701', 202701 (int), datetime."""
    if txt is None or txt == "":
        return None
    if isinstance(txt, (dt.datetime, dt.date)):
        return txt.year * 100 + txt.month
    if isinstance(txt, (int, float)):
        v = int(txt)
        if 190000 <= v <= 210012:
            aaaa, mm = divmod(v, 100)
            if 1 <= mm <= 12:
                return v
        return None
    s = _s(txt)
    m = re.match(r"^(\d{4})[-/]?(\d{1,2})$", s)
    if m:
        anio, mes = int(m.group(1)), int(m.group(2))
        if 1 <= mes <= 12:
            return anio * 100 + mes
    return None


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    nombres = wb.sheet_names
    if not nombres:
        raise RechazoArchivo("El archivo no tiene hojas")
    rows = wb.get_sheet_by_name(nombres[0]).to_python()
    if len(rows) < 2:
        raise RechazoArchivo("Hoja vacía")

    header = [_norm(c) for c in rows[0]]
    col_mes = col_rubro = col_monto = None
    for i, n in enumerate(header):
        if col_mes is None and n in NOMBRES_MES:
            col_mes = i
        if col_rubro is None and n in NOMBRES_RUBRO:
            col_rubro = i
        if col_monto is None and n in NOMBRES_MONTO:
            col_monto = i
    if None in (col_mes, col_rubro, col_monto):
        raise RechazoArchivo(
            f"Header debe tener columnas Mes, Rubro y Monto. Se encontró: {rows[0]}"
        )

    filas: list[dict] = []
    warnings: list[str] = []
    rechazadas = 0

    for r in rows[1:]:
        if not any(r):
            continue
        mes = _parse_mes(r[col_mes] if len(r) > col_mes else "")
        rubro = _s(r[col_rubro] if len(r) > col_rubro else "")
        monto = num_coma_decimal(r[col_monto] if len(r) > col_monto else "")
        if mes is None or not rubro or monto is None:
            rechazadas += 1
            continue
        filas.append({
            "mes": mes,
            "rubro_txt": rubro,
            "monto": monto,
            "estado": "CARGADO",
            "fecha_carga": fecha_corte,
        })

    return LecturaResultado(
        tipo="presupuesto",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=rechazadas,
        resumen={
            "filas_leidas": len(filas),
            "meses": sorted({f["mes"] for f in filas}),
            "rubros": sorted({f["rubro_txt"] for f in filas}),
        },
    )
