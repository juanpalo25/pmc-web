"""Persiste la salida de `Calculo_PMC.js` en SQLite.

Crea una fila `corrida` y carga cada bloque del output en `resultado(corrida_id, bloque,
orden, valores_json)`. Los 17 bloques se guardan uno por uno, sin tipar aún (Fase 3).

Uso:
    python -m pmc.engine.guardar_salida --output data/output.json
        [--mes-pmc 46388 --corte 46358]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

from pmc import db

# Nombres canónicos de los bloques que emite el motor (Calculo_PMC.js).
BLOQUES = (
    "PMC",
    "AjustePMC",
    "VentaMes",
    "VentaFutura",
    "VentaLocal",
    "ControlForecast",
    "CoberturaCalc",
    "FMGCalc",
    "Despachos",
    "IngresosCalc",
    "Excedentes",
    "DetalleOC",
    "Alertas",
    "Seguimiento",
    "Prioritarios",
    "BajaRotacion",
)


def _get_param_int(conn: sqlite3.Connection, clave: str) -> int | None:
    row = conn.execute(
        "SELECT valor FROM param WHERE nivel = 'total' AND clave = ?;", (clave,)
    ).fetchone()
    if not row:
        return None
    try:
        return int(float(json.loads(row["valor"])))
    except (TypeError, ValueError):
        return None


def guardar(output_path: Path, mes_pmc: int | None = None, corte: int | None = None,
            db_path: Path | None = None) -> int:
    with open(output_path, encoding="utf-8") as f:
        data = json.load(f)

    conn = db.connect(db_path)
    try:
        if mes_pmc is None:
            meta = data.get("Meta") or {}
            mes_pmc = int(meta.get("month") or _get_param_int(conn, "Mes PMC") or 0)
        if corte is None:
            meta = data.get("Meta") or {}
            corte = int(meta.get("cut") or _get_param_int(conn, "Corte de stock") or 0)
        if not mes_pmc or not corte:
            raise ValueError("Falta Mes PMC o corte para registrar la corrida")

        with db.transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO corrida (mes_pmc, fecha_corte, estado, fin)
                VALUES (?, ?, 'ok', datetime('now'))
                RETURNING id;
                """,
                (mes_pmc, corte),
            )
            corrida_id = cur.fetchone()["id"]

            for bloque in BLOQUES:
                filas: list[Any] = data.get(bloque) or []
                if not isinstance(filas, list):
                    continue
                conn.executemany(
                    """
                    INSERT INTO resultado (corrida_id, bloque, orden, valores_json)
                    VALUES (?, ?, ?, ?);
                    """,
                    [
                        (corrida_id, bloque, i, json.dumps(fila, ensure_ascii=False))
                        for i, fila in enumerate(filas)
                    ],
                )
        return corrida_id
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="Guarda output del motor en SQLite.")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--mes-pmc", type=int)
    ap.add_argument("--corte", type=int)
    ap.add_argument("--db", type=Path, default=None)
    args = ap.parse_args()

    corrida_id = guardar(args.output, args.mes_pmc, args.corte, args.db)
    print(f"corrida_id={corrida_id} (datos de {args.output})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
