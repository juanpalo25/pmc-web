"""Test end-to-end de Fase 2: `rebuild` → `correr_pmc` → `paridad` sigue OK.

Verifica que todo el flujo funciona desde cero y que las integraciones nuevas
(hábiles, familias FMG) no rompen la paridad base.

Skipea si falta el kit o Node.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KIT_MODELO = Path("referencia/kit/Modelo_PMC.xlsx")
KIT_HISTORICO = Path("referencia/kit/Historico_PMC.csv")


def _node_disponible() -> bool:
    return shutil.which("node") is not None


@pytest.mark.skipif(not KIT_MODELO.exists() or not KIT_HISTORICO.exists(),
                    reason="Faltan archivos del kit en referencia/kit/")
@pytest.mark.skipif(not _node_disponible(), reason="Node no está en PATH")
def test_rebuild_y_paridad(tmp_path: Path):
    """Reconstruye desde cero + corre PMC + valida paridad contra el libro.

    Al correr `rebuild` con `--con-paridad`, la semilla paridad carga Stock/OCEmitidas/
    VentasMes del Modelo_PMC.xlsx en `_kit_hoja_raw` (igual que Fase 1). La migración
    inicial carga el resto. Después, `correr_pmc` debe seguir produciendo 12/12
    bloques comparables al libro.
    """
    db_path = tmp_path / "pmc.sqlite"
    repo = Path(__file__).resolve().parent.parent

    # 1) Rebuild con paridad
    rebuild_cmd = [sys.executable, "-m", "pmc.ingest.rebuild",
                   "--db", str(db_path), "--con-paridad"]
    env = dict(os.environ, PYTHONIOENCODING="utf-8", DB_PATH=str(db_path))
    res = subprocess.run(rebuild_cmd, capture_output=True, text=True, cwd=str(repo), env=env,
                         encoding="utf-8")
    assert res.returncode == 0, f"rebuild falló:\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    assert "Migraciones" in res.stdout
    assert "Kit cargado" in res.stdout or "faltan archivos" in res.stdout

    # 2) Correr PMC contra la base reconstruida
    correr_cmd = [sys.executable, "-m", "pmc.pipeline.correr_pmc",
                  "--db", str(db_path), "--tmp", str(tmp_path / "tmp")]
    res = subprocess.run(correr_cmd, capture_output=True, text=True, cwd=str(repo), env=env,
                         encoding="utf-8")
    assert res.returncode == 0, f"correr_pmc falló:\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    assert "corrida_id" in res.stdout
    assert "Motor OK" in res.stdout

    # 3) Validar paridad contra el libro
    paridad_cmd = [sys.executable, "-m", "scripts.paridad",
                   "--libro", str(KIT_MODELO), "--db", str(db_path)]
    res = subprocess.run(paridad_cmd, capture_output=True, text=True, cwd=str(repo), env=env,
                         encoding="utf-8")
    assert "PARIDAD OK" in res.stdout, (
        f"Paridad falló.\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    )
