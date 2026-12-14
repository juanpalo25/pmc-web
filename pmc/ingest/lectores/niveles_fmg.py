"""Lector de `Niveles FMG` — mínimos de exhibición por SKU/familia × local.

**Pendiente de muestra real** (Sole, Niveles — ver `docs/DEFINICIONES_14-12.md` §4).
Interfaz estable: `leer(path, fecha_corte) -> LecturaResultado`. Mientras no haya
muestra, devuelve 0 filas con un warning explícito. El cargador registrará la carga
con `estado = 'ignorado'`.

TODO(columnas): cuando el archivo llegue, definir el header esperado. Previsto:
SKU · Local · Mínimo (SKU) · Familia · Local · Mínimo (familia).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import LecturaResultado


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    return LecturaResultado(
        tipo="niveles_fmg",
        fecha_corte=fecha_corte,
        filas=[],
        warnings=[
            "Lector de 'Niveles FMG' pendiente de muestra. "
            "El archivo se registra como ignorado hasta tener el formato definitivo. "
            "Mientras tanto, los mínimos se editan desde la app."
        ],
        filas_rechazadas=0,
        resumen={"pendiente": True, "archivo": path.name},
    )
