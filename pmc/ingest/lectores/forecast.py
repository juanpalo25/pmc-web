"""Lector de `Facturacion_y_unidades por local y rubro` (forecast).

Estructura confirmada:
- Dos hojas relevantes: `Base de unidades` y `Base de facturación`.
- Fila 0: título con el año (`Unidades de origen 2027`).
- Fila 4: header (`Local, Modo, Rubro, Enero, Febrero, ..., Diciembre`) — 15 cols.
- **Fila 5+**: datos. Dos filas por (local, rubro): una con modo=COMPRA y otra con modo=CONSIGNA.
- El año va en el **nombre del archivo** → se pasa como parámetro.

Según §4b (Fase 5): el forecast va sin apertura Compra/Consigna. Acá **sumamos**
COMPRA + CONSIGNA por (local, rubro, mes) y guardamos apertura en NULL.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import LecturaResultado, RechazoArchivo, abrir_libro, num_coma_decimal, _s

FILA_HEADER = 4
FILA_PRIMER_DATO = 5

MES_NOMBRE_A_NUM = {
    "ENERO": 1, "FEBRERO": 2, "MARZO": 3, "ABRIL": 4, "MAYO": 5, "JUNIO": 6,
    "JULIO": 7, "AGOSTO": 8, "SEPTIEMBRE": 9, "OCTUBRE": 10, "NOVIEMBRE": 11,
    "DICIEMBRE": 12,
}


def _extraer_anio(wb, path: Path, fecha_corte: dt.date) -> int:
    """Busca el año en el título de la hoja; si no lo encuentra, cae al año del nombre."""
    for nombre in wb.sheet_names:
        rows = wb.get_sheet_by_name(nombre).to_python()
        if not rows:
            continue
        titulo = _s(rows[0][0] if rows[0] else "")
        m = re.search(r"\b(20\d{2})\b", titulo)
        if m:
            return int(m.group(1))
    # Fallback: año de la fecha de corte + 1 (el forecast suele ser del año siguiente).
    return fecha_corte.year + 1


def _leer_hoja_base(rows, anio: int, tipo_valor: str) -> list[dict]:
    """tipo_valor: 'unidades' o 'importe'."""
    if len(rows) <= FILA_PRIMER_DATO:
        return []
    header = rows[FILA_HEADER]
    # Confirmar header mínimo
    if len(header) < 15:
        raise RechazoArchivo(
            f"Fila {FILA_HEADER+1}: se esperaban al menos 15 columnas, hay {len(header)}"
        )
    if _s(header[0]).lower() != "local" or _s(header[2]).lower() != "rubro":
        raise RechazoArchivo(
            f"Fila {FILA_HEADER+1}: header inesperado {header[:5]}"
        )
    # Mapear cols 3..14 a número de mes
    mes_por_col: dict[int, int] = {}
    for col in range(3, 15):
        nombre_mes = _s(header[col]).upper()
        if nombre_mes not in MES_NOMBRE_A_NUM:
            raise RechazoArchivo(
                f"Col {col}: esperaba nombre de mes, hay {header[col]!r}"
            )
        mes_por_col[col] = MES_NOMBRE_A_NUM[nombre_mes]

    filas: list[dict] = []
    for r in rows[FILA_PRIMER_DATO:]:
        local_txt = _s(r[0] if len(r) > 0 else "")
        rubro_txt = _s(r[2] if len(r) > 2 else "")
        if not local_txt or not rubro_txt:
            continue
        modo = _s(r[1] if len(r) > 1 else "").upper()
        for col, mes in mes_por_col.items():
            v = num_coma_decimal(r[col] if len(r) > col else "")
            if v is None or v == 0:
                continue
            filas.append({
                "aaaamm": anio * 100 + mes,
                "local_txt": local_txt,
                "rubro_txt": rubro_txt,
                "modo": modo,
                tipo_valor: v,
            })
    return filas


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    # Hojas obligatorias
    for h in ("Base de unidades", "Base de facturación"):
        if h not in wb.sheet_names:
            raise RechazoArchivo(f"Falta la hoja {h!r} (hay {wb.sheet_names})")

    anio = _extraer_anio(wb, path, fecha_corte)

    rows_u = wb.get_sheet_by_name("Base de unidades").to_python()
    rows_v = wb.get_sheet_by_name("Base de facturación").to_python()

    filas_u = _leer_hoja_base(rows_u, anio, "unidades")
    filas_v = _leer_hoja_base(rows_v, anio, "importe")

    # Agrupar por (aaaamm, local, rubro) sumando COMPRA + CONSIGNA. El modo se descarta.
    agrup: dict[tuple[int, str, str], dict] = {}
    for f in filas_u:
        k = (f["aaaamm"], f["local_txt"], f["rubro_txt"])
        agrup.setdefault(k, {"aaaamm": k[0], "local_txt": k[1], "rubro_txt": k[2],
                             "unidades": 0.0, "importe": 0.0})
        agrup[k]["unidades"] += f["unidades"]
    for f in filas_v:
        k = (f["aaaamm"], f["local_txt"], f["rubro_txt"])
        agrup.setdefault(k, {"aaaamm": k[0], "local_txt": k[1], "rubro_txt": k[2],
                             "unidades": 0.0, "importe": 0.0})
        agrup[k]["importe"] += f["importe"]

    filas = list(agrup.values())

    return LecturaResultado(
        tipo="forecast",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=[],
        filas_rechazadas=0,
        resumen={
            "anio": anio,
            "filas_leidas": len(filas),
            "meses": sorted({f["aaaamm"] for f in filas}),
            "locales": sorted({f["local_txt"] for f in filas}),
            "rubros": sorted({f["rubro_txt"] for f in filas}),
        },
    )
