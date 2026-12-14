"""Lector de `KPI Volumen Buffer`.

Alcance Fase 2: solo hoja ` Ingresos` (con espacio inicial, así viene).
- Fila 3: header (`AÑO, MES, FECHA DE INGRESO, FECHA DE VERIFICACION, DIAS DE
  VERIFICACION, ENTREGADO, PROVEEDOR, OC, UNIDADES, BULTOS, Costo..., Ahorro`).
- Fila 4+: datos. Fechas como `datetime.date`. OC puede ser múltiple ("72299/72290").
- Entregado = `AEP` | `DISA` → clave para el día de verificación por punto de entrega.
- Las hojas `Envios Suc. <mes>` quedan pendientes (son reportes de costo logístico que
  por ahora no alimentan al motor; ver CLAUDE.md §3.2.D). TODO(fase 3).
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import LecturaResultado, abrir_libro, _s, _sku

HOJA_INGRESOS = " Ingresos"  # ojo: tiene espacio inicial en la muestra
FILA_HEADER = 3
FILA_PRIMER_DATO = 4
RE_SEP_OC = re.compile(r"[-/]+")


def _explode_oc(txt) -> list[str]:
    s = _s(txt)
    if not s:
        return []
    if s.endswith(".0"):
        s = s[:-2]
    if s.replace("/", "").replace("-", "").isdigit():
        return [p for p in RE_SEP_OC.split(s) if p]
    return [s]


def _to_date(x) -> dt.date | None:
    if x is None or x == "":
        return None
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    return None


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    hoja = None
    # El nombre puede tener variaciones de espacios.
    for cand in wb.sheet_names:
        if cand.strip() == "Ingresos":
            hoja = cand
            break
    if hoja is None:
        return LecturaResultado(
            tipo="kpi_buffer", fecha_corte=fecha_corte, filas=[],
            warnings=[f"No se encontró hoja 'Ingresos' entre {wb.sheet_names}"],
            filas_rechazadas=0, resumen={},
        )

    rows = wb.get_sheet_by_name(hoja).to_python()
    if len(rows) <= FILA_PRIMER_DATO:
        return LecturaResultado(
            tipo="kpi_buffer", fecha_corte=fecha_corte, filas=[],
            warnings=["Hoja Ingresos sin datos"], filas_rechazadas=0, resumen={},
        )

    filas: list[dict] = []
    warnings: list[str] = []

    for r in rows[FILA_PRIMER_DATO:]:
        if len(r) < 10:
            continue
        entregado = _s(r[5]).upper()
        if entregado not in ("AEP", "DISA"):
            continue
        proveedor = _s(r[6])
        oc_txt = _s(r[7])
        if not proveedor or not oc_txt:
            continue
        fecha_ingreso = _to_date(r[2])
        fecha_verif = _to_date(r[3])
        unidades = r[8] if isinstance(r[8], (int, float)) else None
        bultos = r[9] if isinstance(r[9], (int, float)) else None
        for oc in _explode_oc(oc_txt):
            filas.append({
                "oc": oc,
                "proveedor_txt": proveedor,
                "entregado": entregado,
                "fecha_ingreso": fecha_ingreso,
                "fecha_verificacion": fecha_verif,
                "unidades": unidades,
                "bultos": bultos,
            })

    # Nota de alcance: las hojas de envíos las dejamos para Fase 3.
    hojas_pendientes = [n for n in wb.sheet_names if n.lower().startswith("envio")]
    if hojas_pendientes:
        warnings.append(
            f"{len(hojas_pendientes)} hojas de envíos se dejan sin procesar en Fase 2 "
            "(solo Ingresos alimenta el motor)"
        )

    return LecturaResultado(
        tipo="kpi_buffer",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=0,
        resumen={
            "filas_leidas": len(filas),
            "aep": sum(1 for f in filas if f["entregado"] == "AEP"),
            "disa": sum(1 for f in filas if f["entregado"] == "DISA"),
        },
    )
