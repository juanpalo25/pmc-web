"""Semilla de datos para probar paridad (Fase 1).

Carga Stock, OCEmitidas y VentasMes del `Modelo_PMC.xlsx` en la tabla de staging
`_kit_hoja_raw`. Estas hojas, en producción, vienen de los exportes semanales
(Fase 2); acá solo sirven para alimentar la paridad Fase 1.

Uso:
    python -m migracion.semilla_paridad --modelo referencia/kit/Modelo_PMC.xlsx
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pmc import db
from migracion.importar_modelo_actual import (
    HOJAS,
    _hash_archivo,
    leer_modelo,
)

HOJAS_PARIDAD = ("Stock", "OCEmitidas", "VentasMes")


def correr(modelo_path: Path) -> dict[str, int]:
    db.migrar()
    conn = db.connect()
    try:
        print(f"-> Leyendo Modelo_PMC.xlsx ({modelo_path})")
        hojas = leer_modelo(modelo_path)

        hash_modelo = _hash_archivo(modelo_path)

        with db.transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO carga (
                    tipo, archivo, hash_sha256, fecha_corte, estado, mensaje
                ) VALUES ('migracion_paridad', ?, ?, NULL, 'ok',
                         'Snapshot inicial de Stock/OCEmitidas/VentasMes para paridad Fase 1')
                ON CONFLICT(hash_sha256, tipo) DO UPDATE SET ts_ejecucion = datetime('now')
                RETURNING id;
                """,
                (str(modelo_path), hash_modelo),
            )
            carga_id = cur.fetchone()["id"]

            resumen: dict[str, int] = {}
            for hoja in HOJAS_PARIDAD:
                conn.execute("DELETE FROM _kit_hoja_raw WHERE hoja = ?;", (hoja,))
                filas = hojas.get(hoja, [])
                for orden, fila in enumerate(filas):
                    conn.execute(
                        """
                        INSERT INTO _kit_hoja_raw (hoja, orden, valores_json, carga_id)
                        VALUES (?, ?, ?, ?);
                        """,
                        (hoja, orden, json.dumps(fila, default=str), carga_id),
                    )
                resumen[hoja] = len(filas)

            total = sum(resumen.values())
            conn.execute("UPDATE carga SET filas_ok = ? WHERE id = ?;", (total, carga_id))

        return resumen
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="Semilla para paridad Fase 1 (Stock/OCEmitidas/VentasMes).")
    ap.add_argument("--modelo", type=Path, required=True)
    args = ap.parse_args()
    if not args.modelo.exists():
        print(f"No existe: {args.modelo}", file=sys.stderr)
        return 2

    _ = HOJAS  # mantiene el import vivo (misma lista que usa `importar_modelo_actual`)
    resumen = correr(args.modelo)
    print("\nResumen (filas insertadas en _kit_hoja_raw):")
    for h, n in resumen.items():
        print(f"  {h:12s} {n:>8d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
