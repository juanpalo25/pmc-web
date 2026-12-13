"""Unit tests de `armar_entrada`. Usa la BD poblada que deja la migración local."""
from __future__ import annotations

from pathlib import Path

import pytest

from pmc.engine import armar_entrada

DB = Path("data/pmc.sqlite")


@pytest.fixture(scope="module")
def db_poblada() -> Path:
    if not DB.exists():
        pytest.skip(f"{DB} no existe - correr migración y semilla_paridad primero")
    return DB


def test_armar_estructura_18_claves(db_poblada: Path) -> None:
    data = armar_entrada.armar(db_poblada)
    esperado = set(armar_entrada.ANCHO_HOJA) | {"Historial"}
    assert set(data.keys()) == esperado


def test_anchos_por_hoja(db_poblada: Path) -> None:
    data = armar_entrada.armar(db_poblada)
    for hoja, ancho in armar_entrada.ANCHO_HOJA.items():
        for i, fila in enumerate(data[hoja][:50]):
            assert len(fila) == ancho, f"{hoja}[{i}] tiene {len(fila)} cols, se esperaban {ancho}"


def test_rubros_usan_nombre_kit_con_tilde(db_poblada: Path) -> None:
    data = armar_entrada.armar(db_poblada)
    nombres = {r[0] for r in data["Rubros"]}
    # El motor hace match literal contra Productos/Forecast; necesita las tildes.
    assert "Cosmética" in nombres
    assert "Juguetería" in nombres
    assert "Relojería" in nombres


def test_historial_filas_son_strings(db_poblada: Path) -> None:
    """Replica el formato CSV del POC (csv.DictReader devuelve todo como str)."""
    data = armar_entrada.armar(db_poblada)
    assert data["Historial"], "Historial vacío - correr migración primero"
    fila = data["Historial"][0]
    assert all(isinstance(x, str) for x in fila), fila


def test_configuracion_preserva_claves_del_kit(db_poblada: Path) -> None:
    data = armar_entrada.armar(db_poblada)
    claves = {r[0] for r in data["Configuracion"]}
    # El motor las lee literalmente; no se pueden normalizar.
    assert {"Mes PMC", "Corte de stock", "Dias AEP", "Deposito 1"} <= claves


def test_override_mes_pmc(db_poblada: Path) -> None:
    data = armar_entrada.armar(db_poblada, override={"Mes PMC": 99999})
    config = {r[0]: r[1] for r in data["Configuracion"]}
    assert config["Mes PMC"] == 99999
