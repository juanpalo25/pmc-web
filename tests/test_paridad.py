"""End-to-end de paridad: corre pipeline completo y valida contra el libro.

Requiere `referencia/kit/Modelo_PMC.xlsx`, `referencia/kit/Historico_PMC.csv` y Node.
Si faltan, se skipea (el repo no incluye datos reales).
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

MODELO = Path("referencia/kit/Modelo_PMC.xlsx")
HISTORICO = Path("referencia/kit/Historico_PMC.csv")


def _node_disponible() -> bool:
    return shutil.which("node") is not None


@pytest.mark.skipif(not MODELO.exists() or not HISTORICO.exists(),
                    reason="Faltan archivos del kit en referencia/kit/")
@pytest.mark.skipif(not _node_disponible(), reason="Node no está en PATH")
def test_pipeline_paridad_contra_libro(tmp_path: Path) -> None:
    import subprocess
    import sys

    repo = Path(__file__).resolve().parent.parent
    cmd = [sys.executable, "-m", "scripts.paridad",
           "--libro", str(MODELO), "--corrida-id", "1"]
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=str(repo),
                         encoding="utf-8")
    assert "PARIDAD OK" in res.stdout, (
        f"scripts.paridad falló. stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    )
