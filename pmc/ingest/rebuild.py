"""Reconstruye `data/pmc.sqlite` desde cero: migración inicial + Entrada + cambios.

Garantiza que los 3 equipos converjan a la misma base aplicando el mismo input
determinístico. Útil cuando una PC rompe la base o para instalar en una nueva.

Pasos:
  1. Borra `data/pmc.sqlite` (o la ruta pasada).
  2. `db.migrar()` corre todas las migraciones.
  3. Si están disponibles los archivos del kit, corre `importar_modelo_actual`
     y opcionalmente `semilla_paridad` (--con-paridad).
  4. `ingestor.actualizar()` procesa toda `PMC/Entrada/` + `PMC/Config/cambios/`.

Uso:
    python -m pmc.ingest.rebuild
    python -m pmc.ingest.rebuild --con-paridad
    python -m pmc.ingest.rebuild --kit-modelo ruta\\Modelo_PMC.xlsx --kit-historico ruta\\Historico_PMC.csv
"""
from __future__ import annotations

import argparse
from pathlib import Path

from pmc import db
from pmc.config import settings

from . import ingestor

KIT_MODELO_DEFAULT = Path("referencia/kit/Modelo_PMC.xlsx")
KIT_HISTORICO_DEFAULT = Path("referencia/kit/Historico_PMC.csv")


def _limpiar_base(db_path: Path) -> None:
    for suf in ("", "-wal", "-shm", "-journal"):
        p = Path(str(db_path) + suf)
        if p.exists():
            p.unlink()


def rebuild(
    db_path: Path | None = None,
    kit_modelo: Path | None = None,
    kit_historico: Path | None = None,
    con_paridad: bool = False,
    entrada: Path | None = None,
    cambios: Path | None = None,
) -> dict:
    """Devuelve un resumen por paso."""
    db_path = db_path or settings.db_path
    _limpiar_base(db_path)

    # 1) Migraciones
    aplicadas = db.migrar(db_path)
    resultado = {"migraciones_aplicadas": aplicadas}

    # 2) Migración inicial desde el kit (si están los archivos)
    kit_modelo = kit_modelo or KIT_MODELO_DEFAULT
    kit_historico = kit_historico or KIT_HISTORICO_DEFAULT
    if kit_modelo.exists() and kit_historico.exists():
        from migracion.importar_modelo_actual import correr as importar_kit
        import os
        # importar_modelo_actual usa db.connect() sin args → settings.db_path.
        # Tenemos que exportar el DB_PATH si es distinto.
        if db_path != settings.db_path:
            os.environ["DB_PATH"] = str(db_path)
        resultado["kit"] = importar_kit(kit_modelo, kit_historico)
    else:
        resultado["kit"] = {"omitido": "faltan archivos en referencia/kit/"}

    # 3) Semilla paridad opcional
    if con_paridad and kit_modelo.exists():
        from migracion.semilla_paridad import correr as semilla_paridad
        resultado["paridad"] = semilla_paridad(kit_modelo)

    # 4) Ingestor sobre Entrada + cambios
    resumen = ingestor.actualizar(entrada, cambios, db_path)
    resultado["procesados"] = len(resumen.procesados)
    resultado["procesados_ok"] = sum(1 for p in resumen.procesados if p.estado == "ok")
    resultado["rechazados_por_nombre"] = len(resumen.rechazados)
    resultado["eventos_aplicados"] = resumen.eventos_aplicados
    resultado["eventos_rechazados"] = len(resumen.eventos_rechazados)
    resultado["_resumen"] = resumen  # para imprimir en CLI

    return resultado


def main() -> int:
    ap = argparse.ArgumentParser(description="Reconstruye la base PMC desde cero.")
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--kit-modelo", type=Path, default=None)
    ap.add_argument("--kit-historico", type=Path, default=None)
    ap.add_argument("--con-paridad", action="store_true",
                    help="Incluye semilla_paridad (Stock/OCEmitidas/VentasMes del Modelo_PMC.xlsx)")
    ap.add_argument("--entrada", type=Path, default=None)
    ap.add_argument("--cambios", type=Path, default=None)
    args = ap.parse_args()

    print("Rebuild: borrando base + aplicando migraciones + migración inicial + ingest...")
    r = rebuild(
        db_path=args.db,
        kit_modelo=args.kit_modelo,
        kit_historico=args.kit_historico,
        con_paridad=args.con_paridad,
        entrada=args.entrada,
        cambios=args.cambios,
    )
    print(f"\nMigraciones: {r['migraciones_aplicadas']}")
    if "kit" in r and "omitido" not in r.get("kit", {}):
        kit = r["kit"]
        print(f"Kit cargado: {sum(kit.values())} filas totales")
    print(f"Archivos procesados: {r['procesados_ok']} / {r['procesados']} "
          f"(rechazos por nombre: {r['rechazados_por_nombre']})")
    print(f"Eventos aplicados: {r['eventos_aplicados']} "
          f"(rechazados: {r['eventos_rechazados']})")
    print("\n" + r["_resumen"].tabla())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
