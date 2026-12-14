"""Lector de `Plazos de Pago Proveedores` — override de plazos y formas de pago.

**Pendiente de muestra real** (registro histórico de Juan — ver `docs/DEFINICIONES_14-12.md` §4).
Interfaz estable: `leer(path, fecha_corte) -> LecturaResultado`. Mientras no haya
muestra, devuelve 0 filas con un warning explícito.

TODO(columnas): cuando el archivo llegue, definir el header esperado. Previsto:
Proveedor · Plazo (días hábiles) · Forma de pago · Observaciones · Vigencia desde.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import LecturaResultado


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    return LecturaResultado(
        tipo="plazos_pago",
        fecha_corte=fecha_corte,
        filas=[],
        warnings=[
            "Lector de 'Plazos de Pago Proveedores' pendiente de muestra. "
            "El archivo se registra como ignorado hasta tener el formato definitivo. "
            "Mientras tanto, los plazos y formas de pago se editan desde la app."
        ],
        filas_rechazadas=0,
        resumen={"pendiente": True, "archivo": path.name},
    )
