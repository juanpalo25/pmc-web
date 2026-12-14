"""Lectores por tipo de archivo. Cada módulo expone `leer(path, fecha_corte) -> LecturaResultado`.

Contrato común:
- No toca la base. Solo lee el archivo y normaliza.
- Devuelve filas *tipadas* listas para que `pmc.ingest.cargar` haga el upsert.
- Las decisiones de qué hacer con las filas (crear productos faltantes, resolver mapeos,
  etc.) viven en el cargador, no acá.
- Si la estructura del archivo cambió (fila/col no es la esperada), levanta
  `RechazoArchivo` con un mensaje claro.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EP = dt.datetime(1899, 12, 30)


@dataclass
class LecturaResultado:
    """Resultado de leer un archivo del jefe."""
    tipo: str
    fecha_corte: dt.date
    filas: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    filas_rechazadas: int = 0
    resumen: dict[str, Any] = field(default_factory=dict)


class RechazoArchivo(Exception):
    """El archivo no se puede procesar por un problema estructural."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


# ---------------------------------------------------------------------------
# Helpers de parseo
# ---------------------------------------------------------------------------


MESES_ES_A_NUM = {
    "ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AGO": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DIC": 12,
}


def parsear_fecha_es(txt: Any) -> dt.date | None:
    """Parsea `02-OCT-2026` → date. Devuelve None si no se puede."""
    if txt is None:
        return None
    if isinstance(txt, dt.datetime):
        return txt.date()
    if isinstance(txt, dt.date):
        return txt
    s = str(txt).strip()
    if not s:
        return None
    try:
        dia_s, mes_s, anio_s = s.split("-")
        return dt.date(int(anio_s), MESES_ES_A_NUM[mes_s.upper()], int(dia_s))
    except (ValueError, KeyError):
        return None


def serial_excel(fecha: dt.date | dt.datetime) -> int:
    """Convierte a serial Excel (días desde 1899-12-30)."""
    if isinstance(fecha, dt.datetime):
        return (fecha.date() - EP.date()).days
    return (fecha - EP.date()).days


def num_coma_decimal(txt: Any) -> float | None:
    """Parsea '165,00' → 165.0. Acepta números directos."""
    if txt is None or txt == "":
        return None
    if isinstance(txt, (int, float)):
        return float(txt)
    s = str(txt).strip().replace(" ", "")
    if not s:
        return None
    s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _s(x: Any) -> str:
    if x is None:
        return ""
    return str(x).strip()


def _sku(x: Any) -> str:
    """Normaliza SKU: calamine puede devolver '665026.0' cuando era numérico en el Excel."""
    s = _s(x)
    if s.endswith(".0"):
        try:
            # Solo recortar si es un entero float exacto
            if float(s).is_integer():
                return s[:-2]
        except ValueError:
            pass
    return s


def aaaamm_de_fecha(fecha: dt.date) -> int:
    return fecha.year * 100 + fecha.month


# ---------------------------------------------------------------------------
# Lectura cruda con python-calamine
# ---------------------------------------------------------------------------


def abrir_libro(path: Path):
    """Importación perezosa de python-calamine para que el módulo se pueda importar sin la dep."""
    from python_calamine import CalamineWorkbook
    return CalamineWorkbook.from_path(path)


def leer_hoja(wb, nombre: str) -> list[list[Any]]:
    if nombre not in wb.sheet_names:
        raise RechazoArchivo(f"Falta la hoja {nombre!r} (hojas disponibles: {wb.sheet_names})")
    return wb.get_sheet_by_name(nombre).to_python()
