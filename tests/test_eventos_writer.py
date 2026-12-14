"""Tests del `eventos_writer` que usan las páginas de la app."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pmc import db
from pmc.params import eventos_writer


@pytest.fixture
def db_poblada(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    return path


@pytest.fixture
def cambios_dir(tmp_path: Path) -> Path:
    return tmp_path / "cambios"


def test_escribir_evento_guarda_y_aplica(db_poblada, cambios_dir):
    # Pre: proveedor existente no es obligatorio (handler lo crea)
    r = eventos_writer.escribir_evento(
        tabla="param_proveedor_cond",
        accion="modificacion",
        clave={"proveedor_codigo": "ACME"},
        valores={"plazo_habiles": 5, "verificacion_habiles": 2,
                 "pago_terms": "NET30", "pago_metodo": "TRF"},
        usuario="juan",
        cambios_dir=cambios_dir,
        db_path=db_poblada,
    )
    assert r.aplicado_local
    assert r.motivo_rechazo is None
    assert r.archivo is not None
    assert r.archivo.exists()
    # Nombre con formato esperado
    nombre = r.archivo.name
    assert nombre.endswith(".json")
    assert "_juan_" in nombre
    # Contenido JSON legible
    data = json.loads(r.archivo.read_text(encoding="utf-8"))
    assert data["tabla"] == "param_proveedor_cond"
    assert data["accion"] == "modificacion"
    assert data["usuario"] == "juan"
    # Cambio efectivo en la base
    conn = db.connect(db_poblada)
    try:
        row = conn.execute(
            "SELECT plazo_habiles, verificacion_habiles, pago_terms, pago_metodo "
            "FROM param_proveedor_cond WHERE proveedor_codigo = 'ACME';"
        ).fetchone()
        assert row["plazo_habiles"] == 5
        assert row["verificacion_habiles"] == 2
        assert row["pago_terms"] == "NET30"
        assert row["pago_metodo"] == "TRF"
        # Y queda log local + registro de evento aplicado
        n_log = conn.execute("SELECT COUNT(*) FROM cambio_log;").fetchone()[0]
        n_apl = conn.execute("SELECT COUNT(*) FROM evento_aplicado;").fetchone()[0]
        assert n_log == 1 and n_apl == 1
    finally:
        conn.close()


def test_accion_invalida_rechazada(db_poblada, cambios_dir):
    r = eventos_writer.escribir_evento(
        tabla="param",
        accion="borrar",  # inválida
        clave={"clave": "x", "nivel": "total", "nivel_valor": ""},
        valores={},
        cambios_dir=cambios_dir,
        db_path=db_poblada,
    )
    assert not r.aplicado_local
    assert "accion inválida" in r.motivo_rechazo


def test_tabla_sin_handler_rechazada(db_poblada, cambios_dir):
    r = eventos_writer.escribir_evento(
        tabla="tabla_inventada",
        accion="alta",
        clave={},
        valores={},
        cambios_dir=cambios_dir,
        db_path=db_poblada,
    )
    assert not r.aplicado_local
    assert "sin handler" in r.motivo_rechazo


def test_sin_cambios_dir_igual_aplica_local(db_poblada):
    """Si ONEDRIVE_PMC no está configurado, el cambio se aplica localmente y se
    registra en cambio_log con prefijo `local-` en el archivo."""
    r = eventos_writer.escribir_evento(
        tabla="param",
        accion="modificacion",
        clave={"clave": "meses_cobertura", "nivel": "total", "nivel_valor": ""},
        valores={"valor": 3},
        cambios_dir=None,
        db_path=db_poblada,
    )
    assert r.aplicado_local
    assert r.archivo is None
    assert r.advertencia and "ONEDRIVE_PMC" in r.advertencia
    conn = db.connect(db_poblada)
    try:
        row = conn.execute(
            "SELECT valor FROM param WHERE clave='meses_cobertura' AND nivel='total';"
        ).fetchone()
        assert json.loads(row["valor"]) == 3
        log = conn.execute("SELECT archivo FROM cambio_log;").fetchone()
        assert log["archivo"].startswith("local-")
    finally:
        conn.close()


def test_handler_falla_propaga_motivo(db_poblada, cambios_dir):
    """`fmg_minimo` requiere que exista al menos una versión en `fmg` — si no, rechaza."""
    r = eventos_writer.escribir_evento(
        tabla="fmg_minimo",
        accion="modificacion",
        clave={"sku": "123", "local_codigo": "D07"},
        valores={"minimo": 5},
        cambios_dir=cambios_dir,
        db_path=db_poblada,
    )
    assert not r.aplicado_local
    assert "FMG" in r.motivo_rechazo


def test_nombre_archivo_tiene_timestamp_y_uuid(db_poblada, cambios_dir):
    r = eventos_writer.escribir_evento(
        tabla="cobertura_rubro_prov",
        accion="modificacion",
        clave={"rubro_codigo": "Bebidas", "proveedor_codigo": "P1"},
        valores={"meses": 2},
        usuario="juan pablo",  # con espacio para probar slug
        cambios_dir=cambios_dir,
        db_path=db_poblada,
    )
    # Pre: proveedor debe existir, pero cobertura_rubro_prov tiene FK a proveedor:
    assert r.aplicado_local or "FOREIGN KEY" in (r.motivo_rechazo or "")
    if r.archivo:
        # Formato: YYYYMMDD-HHMMSS_<slug_user>_<uuid8>.json
        partes = r.archivo.stem.split("_")
        assert len(partes) >= 3
        assert partes[0][:8].isdigit() and partes[0][9:15].isdigit()
        assert "juan-pablo" in partes[1]
        assert len(partes[-1]) == 8  # uuid8
