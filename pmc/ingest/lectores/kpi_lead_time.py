"""Lector de `KPI Lead Time Ingresos DISA`.

Estructura:
- Hojas por mes (`Enero 26`, ..., `Diciembre 26`) + hoja `GRAFICOS` (resumen, se ignora).
- Cada hoja de mes:
  - Fila 0: promedios globales (ignorar).
  - Fila 1: vacía.
  - Fila 2: header (Proveedor, Rubro, OC, Unidades, SKU, Bultos, Fecha de O/C,
    Fecha solicitud de turno, Fecha de turno, Fecha carga portal, Días..., ...).
  - Fila 3+: datos. Fechas como datetime.date. OC puede ser múltiple: "72742-72743",
    "73086-TST-GWP", "72299/72290" → se hace explode.
- Alcance Fase 2: guardamos las fechas crudas + proveedor + OC + SKU + unidades en
  `lead_time_oc`. Las medianas se calculan en el armar_entrada.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import LecturaResultado, abrir_libro, _s, _sku, parsear_fecha_es

HOJA_RESUMEN = "GRAFICOS"
FILA_HEADER = 2
FILA_PRIMER_DATO = 3

# OCs pueden venir separadas por "-" o "/"
RE_SEP_OC = re.compile(r"[-/]+")


def _explode_oc(txt) -> list[str]:
    s = _s(txt)
    if not s:
        return []
    # Caso frecuente: calamine devuelve '72766.0' cuando era numérico en Excel.
    if s.endswith(".0"):
        s = s[:-2]
    # Caso simple: todo numérico, posiblemente con separadores
    limpio = s.replace("/", "").replace("-", "")
    if limpio.isdigit():
        return [p for p in RE_SEP_OC.split(s) if p]
    # Con letras (TST, GWP, etc.): dejamos como una sola OC combinada; la app lo revisa.
    return [s]


def _to_date(x) -> dt.date | None:
    if x is None or x == "":
        return None
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    # Puede venir como float (serial excel) o string con fecha ES.
    f = parsear_fecha_es(x)
    return f


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    filas: list[dict] = []
    warnings: list[str] = []
    hojas_leidas: list[str] = []

    for nombre in wb.sheet_names:
        if nombre == HOJA_RESUMEN:
            continue
        rows = wb.get_sheet_by_name(nombre).to_python()
        if len(rows) <= FILA_PRIMER_DATO:
            continue
        hojas_leidas.append(nombre)
        for r in rows[FILA_PRIMER_DATO:]:
            if len(r) < 10:
                continue
            proveedor = _s(r[0])
            oc_txt = _s(r[2])
            if not proveedor or not oc_txt:
                continue
            fecha_oc = _to_date(r[6])
            fecha_sol = _to_date(r[7])
            fecha_turno = _to_date(r[8])
            fecha_portal = _to_date(r[9])
            if fecha_oc is None:
                continue
            unidades = r[3] if isinstance(r[3], (int, float)) else None
            sku = _sku(r[4]) if r[4] else ""
            bultos = r[5] if isinstance(r[5], (int, float)) else None
            for oc in _explode_oc(oc_txt):
                filas.append({
                    "oc": oc,
                    "proveedor_txt": proveedor,
                    "rubro_txt": _s(r[1]),
                    "fecha_oc": fecha_oc,
                    "fecha_solicitud": fecha_sol,
                    "fecha_turno": fecha_turno,
                    "fecha_portal": fecha_portal,
                    "unidades": unidades,
                    "sku": sku,
                    "bultos": bultos,
                })

    return LecturaResultado(
        tipo="kpi_lead_time",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=0,
        resumen={
            "hojas": hojas_leidas,
            "filas_leidas": len(filas),
            "oc_unicas": len({(f["oc"], f["proveedor_txt"]) for f in filas}),
        },
    )
