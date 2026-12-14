"""Pipeline end-to-end: armar entrada → correr motor → guardar salida.

Uso:
    python -m pmc.pipeline.correr_pmc
    python -m pmc.pipeline.correr_pmc --mes-pmc 46388 --corte 46358 --tmp data/tmp
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from pmc import db
from pmc.config import settings
from pmc.engine import armar_entrada, guardar_salida

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
RUN_ENGINE_JS = ENGINE_DIR / "run_engine.js"


def correr(
    mes_pmc: int | None = None,
    corte: int | None = None,
    tmp_dir: Path | None = None,
    db_path: Path | None = None,
    guardar_db: bool = True,
    meses_cobertura_total: float | None = None,
    ignorar_confirmar: bool = False,
    nota: str | None = None,
) -> dict:
    """Pipeline end-to-end.

    Overrides opcionales para escenarios:
    - `meses_cobertura_total`: reemplaza meses de cobertura en TODOS los rubros.
    - `ignorar_confirmar`: toggle "OC confirmar: contar" (emite todas como `No`).
    - `nota`: queda en `corrida.nota` para identificar escenarios en la lista.
    """
    db.migrar(db_path)
    tmp_dir = tmp_dir or (settings.root / "data" / "tmp")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    input_path = tmp_dir / "input.json"
    output_path = tmp_dir / "output.json"

    override: dict = {}
    if mes_pmc is not None:
        override["Mes PMC"] = mes_pmc
    if corte is not None:
        override["Corte de stock"] = corte

    print("1) Armando entrada desde SQLite...")
    data = armar_entrada.armar(
        db_path, override,
        meses_cobertura_total=meses_cobertura_total,
        ignorar_confirmar=ignorar_confirmar,
    )
    armar_entrada.escribir(input_path, data)
    sizes = {k: len(v) if isinstance(v, list) else 1 for k, v in data.items()}
    print(f"   {input_path} - {sum(v for v in sizes.values() if isinstance(v, int))} filas en total")

    print("2) Corriendo motor Node...")
    proc = subprocess.run(
        [settings.node_bin, str(RUN_ENGINE_JS), str(input_path), str(output_path)],
        capture_output=True, text=True, encoding="utf-8",
    )
    if proc.returncode != 0:
        print("STDOUT:", proc.stdout, file=sys.stderr)
        print("STDERR:", proc.stderr, file=sys.stderr)
        raise RuntimeError(f"run_engine.js devolvio {proc.returncode}")
    info = json.loads(proc.stdout.strip().splitlines()[-1])
    print(f"   Motor OK ({info['ms']} ms) - bloques: {info['bloques']}")

    if not guardar_db:
        return {"input": input_path, "output": output_path, "bloques": info["bloques"]}

    print("3) Guardando salida en SQLite...")
    corrida_id = guardar_salida.guardar(output_path, mes_pmc, corte, db_path)
    print(f"   corrida_id = {corrida_id}")

    # Nota de escenario, si corresponde
    if nota:
        conn = db.connect(db_path)
        try:
            conn.execute("UPDATE corrida SET nota = ? WHERE id = ?;", (nota, corrida_id))
            conn.commit()
        finally:
            conn.close()

    return {
        "input": input_path,
        "output": output_path,
        "bloques": info["bloques"],
        "corrida_id": corrida_id,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Pipeline PMC end-to-end.")
    ap.add_argument("--mes-pmc", type=int, help="Override serial Excel del mes PMC")
    ap.add_argument("--corte", type=int, help="Override serial Excel del corte")
    ap.add_argument("--tmp", type=Path, help="Carpeta donde dejar input.json/output.json")
    ap.add_argument("--no-guardar", action="store_true", help="No persistir en SQLite (solo archivos)")
    ap.add_argument("--db", type=Path, default=None)
    args = ap.parse_args()

    correr(
        mes_pmc=args.mes_pmc,
        corte=args.corte,
        tmp_dir=args.tmp,
        db_path=args.db,
        guardar_db=not args.no_guardar,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
