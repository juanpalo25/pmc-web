"""Export de una corrida a un .xlsx con las 16 hojas del motor.

Formato similar al kit: cada hoja de salida tiene encabezados con los nombres de
columnas en español (ver `pmc.app.bloques.BLOQUES`). Los datos arrancan en la
fila 2 (fila 1 = header).

El estilo (colores, autofiltros, zebra, formato numérico según nombre de
columna) está en `pmc.export.estilo`. Las fechas que vienen como serial Excel
quedan como número; el formato DD/MM/AAAA se aplica a las columnas cuyo header
contiene "Fecha".
"""
from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path
from typing import BinaryIO

from openpyxl import Workbook

from pmc.app.bloques import BLOQUES, ORDEN_BLOQUES
from pmc.export import estilo


def _escribir_bloque(wb: Workbook, nombre: str, headers: list[str],
                     filas: list[list]) -> None:
    ws = wb.create_sheet(title=nombre[:31])  # Excel limita nombre de hoja a 31 chars
    ws.append(headers)
    for fila in filas:
        # Aseguramos ancho = len(headers); openpyxl acepta celdas None.
        valores = list(fila) + [None] * max(0, len(headers) - len(fila))
        ws.append(valores[:len(headers)])
    estilo.aplicar_estilo_hoja(ws, headers, len(filas))


def exportar_corrida(conn: sqlite3.Connection, corrida_id: int,
                     salida: Path | BinaryIO | None = None) -> bytes:
    """Genera el .xlsx para la corrida. Devuelve bytes. Si `salida` es Path o buffer,
    además escribe ahí."""
    # Metadata en la primera hoja
    meta = conn.execute(
        "SELECT id, mes_pmc, fecha_corte, inicio, fin, estado, nota, es_referencia "
        "FROM corrida WHERE id = ?;",
        (corrida_id,),
    ).fetchone()
    if meta is None:
        raise ValueError(f"No existe corrida #{corrida_id}")

    wb = Workbook()
    # La primera hoja se renombra "Resumen" en vez de la default "Sheet"
    ws = wb.active
    ws.title = "Resumen"
    ws.append(["Campo", "Valor"])
    for campo, valor in dict(meta).items():
        ws.append([campo, valor])
    estilo.aplicar_estilo_resumen(ws)

    # Bloques en orden
    for bloque in ORDEN_BLOQUES:
        headers = BLOQUES[bloque]
        filas = [
            json.loads(r["valores_json"])
            for r in conn.execute(
                "SELECT valores_json FROM resultado WHERE corrida_id = ? AND bloque = ? ORDER BY orden;",
                (corrida_id, bloque),
            )
        ]
        _escribir_bloque(wb, bloque, headers, filas)

    # Serializar
    buf = io.BytesIO()
    wb.save(buf)
    data = buf.getvalue()

    if isinstance(salida, Path):
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_bytes(data)
    elif salida is not None:
        # BinaryIO
        salida.write(data)

    return data
