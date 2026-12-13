"""Compara una corrida PMC guardada en SQLite contra las hojas de salida del libro
`Modelo_PMC.xlsx`. Bloque por bloque, fila por fila, con normalización de tildes y
redondeos.

Uso:
    python -m scripts.paridad --libro referencia/kit/Modelo_PMC.xlsx --corrida-id 1
    python -m scripts.paridad --libro referencia/kit/Modelo_PMC.xlsx  # usa la última

Exit code:
    0 si todos los bloques son idénticos (modulo normalización).
    1 si hay diferencias.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterable

import openpyxl

from pmc import db

# Tags que el kit escribe en fila 3 de cada hoja de salida (y nombre de la hoja).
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

# El kit documenta explícitamente que estos bloques NO se escriben en el libro:
# fila 5 dice "El detalle completo se genera al ejecutar Actualizar_PMC.cmd" — la hoja queda vacía.
# Los salteamos: la paridad del motor para estos bloques ya la cubre `output_poc vs output_db`.
BLOQUES_FUERA_DEL_LIBRO = frozenset({"VentaLocal", "Excedentes"})

EP = dt.datetime(1899, 12, 30)


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _norm(x: Any) -> Any:
    if x is None or x == "":
        return None
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, dt.datetime):
        return (x - EP).days + ((x - EP).seconds / 86400 if (x - EP).seconds else 0)
    if isinstance(x, dt.date):
        return (dt.datetime(x.year, x.month, x.day) - EP).days
    if isinstance(x, float):
        if x.is_integer():
            return int(x)
        return round(x, 2)
    if isinstance(x, int):
        return x
    if isinstance(x, str):
        s = _strip_accents(x).strip()
        return s if s else None
    return x


def _norm_row(row: Iterable[Any]) -> tuple:
    # Compacta: strip trailing Nones y normaliza
    normed = [_norm(x) for x in row]
    while normed and normed[-1] is None:
        normed.pop()
    return tuple(normed)


def _leer_hoja_libro(wb, nombre: str) -> list[tuple]:
    """Lee la hoja de salida desde fila 7, col B, hasta la primera fila vacía en col B."""
    if nombre not in wb.sheetnames:
        return []
    ws = wb[nombre]
    out: list[tuple] = []
    for row in ws.iter_rows(min_row=7, min_col=2, values_only=True):
        if row[0] is None or row[0] == "":
            break
        out.append(_norm_row(row))
    return out


def _leer_corrida_db(conn, corrida_id: int, bloque: str) -> list[tuple]:
    out: list[tuple] = []
    for r in conn.execute(
        """
        SELECT valores_json FROM resultado
        WHERE corrida_id = ? AND bloque = ? ORDER BY orden;
        """,
        (corrida_id, bloque),
    ):
        fila = json.loads(r["valores_json"])
        out.append(_norm_row(fila))
    return out


def _ultima_corrida(conn) -> int | None:
    row = conn.execute("SELECT id FROM corrida ORDER BY id DESC LIMIT 1;").fetchone()
    return row["id"] if row else None


def comparar_bloque(libro_rows: list[tuple], db_rows: list[tuple]) -> tuple[bool, str]:
    if len(libro_rows) != len(db_rows):
        return False, f"len libro={len(libro_rows)} != db={len(db_rows)}"
    # Ordenamos ambos para absorber cualquier diferencia de orden que no afecte la semántica.
    libro_sorted = sorted(libro_rows, key=lambda r: tuple(str(x) for x in r))
    db_sorted = sorted(db_rows, key=lambda r: tuple(str(x) for x in r))
    diffs = []
    for i, (a, b) in enumerate(zip(libro_sorted, db_sorted)):
        if a != b:
            diffs.append((i, a, b))
        if len(diffs) >= 5:
            break
    if not diffs:
        return True, f"OK ({len(libro_rows)} filas)"
    txt = [f"DIFF ({len(libro_rows)} filas, primeros {len(diffs)}):"]
    for i, a, b in diffs:
        txt.append(f"  #{i}")
        txt.append(f"    libro: {a}")
        txt.append(f"    db   : {b}")
    return False, "\n".join(txt)


def main() -> int:
    ap = argparse.ArgumentParser(description="Paridad PMC: corrida en SQLite vs hojas del libro.")
    ap.add_argument("--libro", type=Path, required=True)
    ap.add_argument("--corrida-id", type=int)
    ap.add_argument("--db", type=Path, default=None)
    args = ap.parse_args()

    if not args.libro.exists():
        print(f"No existe el libro: {args.libro}", file=sys.stderr)
        return 2

    conn = db.connect(args.db)
    try:
        corrida_id = args.corrida_id or _ultima_corrida(conn)
        if not corrida_id:
            print("No hay corridas guardadas. Correr `python -m pmc.pipeline.correr_pmc` antes.",
                  file=sys.stderr)
            return 2

        meta = conn.execute(
            "SELECT mes_pmc, fecha_corte FROM corrida WHERE id = ?;", (corrida_id,)
        ).fetchone()
        print(f"Comparando corrida_id={corrida_id} (mes_pmc={meta['mes_pmc']}, "
              f"corte={meta['fecha_corte']}) vs {args.libro.name}\n")

        wb = openpyxl.load_workbook(args.libro, data_only=True, read_only=True)
        try:
            iguales = 0
            dif_bloques: list[tuple[str, str]] = []
            for bloque in BLOQUES:
                if bloque in BLOQUES_FUERA_DEL_LIBRO:
                    db_rows = _leer_corrida_db(conn, corrida_id, bloque)
                    print(f"  SKIP {bloque:18s} (no se escribe en el libro; {len(db_rows)} filas en DB)")
                    continue
                libro_rows = _leer_hoja_libro(wb, bloque)
                db_rows = _leer_corrida_db(conn, corrida_id, bloque)
                if not libro_rows and not db_rows:
                    print(f"  SKIP {bloque:18s} (ambos vacíos)")
                    continue
                ok, info = comparar_bloque(libro_rows, db_rows)
                if ok:
                    iguales += 1
                    print(f"  OK   {bloque:18s} {info}")
                else:
                    dif_bloques.append((bloque, info))
                    print(f"  DIFF {bloque:18s} ({info.splitlines()[0]})")
        finally:
            wb.close()

        total = iguales + len(dif_bloques)
        print(f"\nResultado: {iguales}/{total} bloques idénticos")
        if dif_bloques:
            print("\nDetalle de diferencias:")
            for b, info in dif_bloques:
                print(f"\n--- {b} ---")
                print(info)
            return 1
        print("\nPARIDAD OK")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
