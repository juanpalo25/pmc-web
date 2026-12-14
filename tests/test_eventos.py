"""Tests de eventos de configuración (`pmc.ingest.eventos`)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pmc import db
from pmc.ingest import eventos


def _escribir_evento(cambios: Path, nombre: str, data: dict) -> Path:
    path = cambios / nombre
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def db_poblada(tmp_path: Path):
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    return path


@pytest.fixture
def cambios_dir(tmp_path: Path) -> Path:
    d = tmp_path / "cambios"
    d.mkdir()
    return d


def test_alta_cobertura_rubro_prov(db_poblada, cambios_dir):
    _escribir_evento(cambios_dir, "20261214-100000_juan_abc.json", {
        "tabla": "cobertura_rubro_prov",
        "accion": "alta",
        "clave": {"rubro_codigo": "Bebidas", "proveedor_codigo": "ACME"},
        "valores": {"meses": 3},
        "usuario": "juan",
        "timestamp": "2026-12-14T10:00:00+00:00",
    })
    # Para que pase la FK de proveedor, lo creamos (los handlers de param_proveedor_cond
    # lo crean solos, pero cobertura espera que exista).
    conn = db.connect(db_poblada)
    try:
        conn.execute("INSERT INTO proveedor (codigo, nombre) VALUES ('ACME', 'ACME');")
        conn.commit()
    finally:
        conn.close()

    r = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r.aplicados == 1
    assert r.rechazados == []

    conn = db.connect(db_poblada)
    try:
        row = conn.execute(
            "SELECT meses FROM cobertura_rubro_prov WHERE rubro_codigo = 'Bebidas' AND proveedor_codigo = 'ACME';"
        ).fetchone()
        assert row and row["meses"] == 3.0
        # cambio_log registra el cambio
        n = conn.execute("SELECT COUNT(*) FROM cambio_log;").fetchone()[0]
        assert n == 1
    finally:
        conn.close()


def test_idempotencia_misma_corrida_no_duplica(db_poblada, cambios_dir):
    _escribir_evento(cambios_dir, "20261214-100000_juan_abc.json", {
        "tabla": "param_proveedor_cond",
        "accion": "modificacion",
        "clave": {"proveedor_codigo": "ACME"},
        "valores": {"plazo_habiles": 5, "verificacion_habiles": 2},
        "usuario": "juan",
        "timestamp": "2026-12-14T10:00:00+00:00",
    })
    r1 = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r1.aplicados == 1
    r2 = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r2.aplicados == 0
    assert r2.saltados == 1

    conn = db.connect(db_poblada)
    try:
        n = conn.execute("SELECT COUNT(*) FROM evento_aplicado;").fetchone()[0]
        assert n == 1
        n = conn.execute("SELECT COUNT(*) FROM cambio_log;").fetchone()[0]
        assert n == 1
    finally:
        conn.close()


def test_orden_por_timestamp_ultima_gana(db_poblada, cambios_dir):
    """Dos eventos sobre la misma clave: gana el de timestamp mayor."""
    _escribir_evento(cambios_dir, "20261214-120000_juan_a.json", {
        "tabla": "param",
        "accion": "modificacion",
        "clave": {"clave": "meses_cobertura", "nivel": "rubro", "nivel_valor": "Bebidas"},
        "valores": {"valor": 2.0},
        "usuario": "juan",
        "timestamp": "2026-12-14T12:00:00+00:00",
    })
    _escribir_evento(cambios_dir, "20261214-150000_jefe_b.json", {
        "tabla": "param",
        "accion": "modificacion",
        "clave": {"clave": "meses_cobertura", "nivel": "rubro", "nivel_valor": "Bebidas"},
        "valores": {"valor": 3.5},
        "usuario": "jefe",
        "timestamp": "2026-12-14T15:00:00+00:00",
    })
    r = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r.aplicados == 2

    conn = db.connect(db_poblada)
    try:
        row = conn.execute(
            "SELECT valor FROM param WHERE clave='meses_cobertura' AND nivel='rubro' AND nivel_valor='Bebidas';"
        ).fetchone()
        assert row and json.loads(row["valor"]) == 3.5
    finally:
        conn.close()


def test_baja_borra_cobertura(db_poblada, cambios_dir):
    # Primero alta
    conn = db.connect(db_poblada)
    try:
        conn.execute("INSERT INTO proveedor (codigo, nombre) VALUES ('P1', 'P1');")
        conn.execute(
            "INSERT INTO cobertura_rubro_prov (rubro_codigo, proveedor_codigo, meses) VALUES ('Bebidas', 'P1', 2);"
        )
        conn.commit()
    finally:
        conn.close()

    _escribir_evento(cambios_dir, "20261214-120000_juan_bja.json", {
        "tabla": "cobertura_rubro_prov",
        "accion": "baja",
        "clave": {"rubro_codigo": "Bebidas", "proveedor_codigo": "P1"},
        "valores": {},
        "usuario": "juan",
        "timestamp": "2026-12-14T12:00:00+00:00",
    })
    r = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r.aplicados == 1

    conn = db.connect(db_poblada)
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM cobertura_rubro_prov WHERE rubro_codigo='Bebidas' AND proveedor_codigo='P1';"
        ).fetchone()[0]
        assert n == 0
    finally:
        conn.close()


def test_presupuesto_upsert(db_poblada, cambios_dir):
    _escribir_evento(cambios_dir, "20261214-100000_admin_pres.json", {
        "tabla": "presupuesto",
        "accion": "alta",
        "clave": {"mes": 202701, "rubro_codigo": "Bebidas"},
        "valores": {"monto": 500000.0, "estado": "CARGADO"},
        "usuario": "admin",
        "timestamp": "2026-12-14T10:00:00+00:00",
    })
    r = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r.aplicados == 1

    conn = db.connect(db_poblada)
    try:
        row = conn.execute(
            "SELECT monto, estado FROM presupuesto WHERE mes=202701 AND rubro_codigo='Bebidas';"
        ).fetchone()
        assert row and row["monto"] == 500000.0 and row["estado"] == "CARGADO"
    finally:
        conn.close()


def test_evento_invalido_queda_rechazado(db_poblada, cambios_dir):
    # Falta campo 'tabla'
    _escribir_evento(cambios_dir, "20261214-100000_x_bad.json", {
        "accion": "alta",
        "clave": {},
        "valores": {},
        "usuario": "x",
        "timestamp": "2026-12-14T10:00:00+00:00",
    })
    # JSON roto
    (cambios_dir / "20261214-100100_y_broken.json").write_text("not json", encoding="utf-8")
    # Tabla sin handler
    _escribir_evento(cambios_dir, "20261214-100200_z_unk.json", {
        "tabla": "tabla_inventada",
        "accion": "alta",
        "clave": {}, "valores": {},
        "usuario": "z", "timestamp": "2026-12-14T10:02:00+00:00",
    })

    r = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r.aplicados == 0
    assert len(r.rechazados) == 3
    motivos = " | ".join(m for _, m in r.rechazados)
    assert "Faltan campos" in motivos or "tabla" in motivos
    assert "JSON inválido" in motivos
    assert "Sin handler" in motivos


def test_sin_carpeta_cambios(db_poblada, tmp_path: Path):
    r = eventos.aplicar_pendientes(tmp_path / "no_existe", db_poblada)
    assert r.aplicados == 0
    assert r.saltados == 0
    assert r.rechazados == []


def test_fmg_minimo_requiere_version_existente(db_poblada, cambios_dir):
    _escribir_evento(cambios_dir, "20261214-100000_juan_min.json", {
        "tabla": "fmg_minimo",
        "accion": "modificacion",
        "clave": {"sku": "123", "local_codigo": "D07"},
        "valores": {"minimo": 5},
        "usuario": "juan",
        "timestamp": "2026-12-14T10:00:00+00:00",
    })
    r = eventos.aplicar_pendientes(cambios_dir, db_poblada)
    assert r.aplicados == 0
    assert len(r.rechazados) == 1
    assert "FMG" in r.rechazados[0][1]
