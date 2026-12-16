"""Tests del orquestador (`pmc.ingest.ingestor`) con muestras reales.

Escenario: copia 1-2 archivos del kit a una carpeta temporal, corre `actualizar()`
y verifica que la base queda con los contadores esperados. Si no están los archivos
del kit, se skipea.
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path

import pytest

from pmc import db
from pmc.ingest import ingestor

MUESTRAS = Path("referencia/muestras")


def _require(nombre: str) -> Path:
    path = MUESTRAS / nombre
    if not path.exists():
        pytest.skip(f"Falta la muestra {nombre}")
    return path


@pytest.fixture
def db_vacia(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    return path


@pytest.fixture
def entrada_con_stock(tmp_path: Path) -> Path:
    muestra = _require("Stock PMC.xls")
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    # Renombramos la muestra al formato oficial (prefijo + fecha).
    nuevo = entrada / "Stock PMC 2026-12-02.xls"
    shutil.copy(muestra, nuevo)
    return entrada


def test_ingestor_procesa_stock_pmc(db_vacia: Path, entrada_con_stock: Path):
    resumen = ingestor.actualizar(entrada=entrada_con_stock, cambios=None, db_path=db_vacia)
    assert len(resumen.procesados) == 1
    p = resumen.procesados[0]
    assert p.estado == "ok"
    assert p.tipo == "stock_pmc"
    assert p.fecha_corte == dt.date(2026, 12, 2)
    assert p.filas > 10_000

    # Verifico que llegó a stock_foto
    conn = db.connect(db_vacia)
    try:
        n = conn.execute("SELECT COUNT(*) FROM stock_foto WHERE fuente = 'stock_pmc';").fetchone()[0]
        assert n > 10_000
        n_cargas = conn.execute("SELECT COUNT(*) FROM carga WHERE tipo = 'stock_pmc' AND estado = 'ok';").fetchone()[0]
        assert n_cargas == 1
    finally:
        conn.close()


def test_ingestor_es_idempotente(db_vacia: Path, entrada_con_stock: Path):
    r1 = ingestor.actualizar(entrada=entrada_con_stock, db_path=db_vacia)
    assert r1.procesados and r1.procesados[0].estado == "ok"
    r2 = ingestor.actualizar(entrada=entrada_con_stock, db_path=db_vacia)
    # Segunda vez, ya está en `carga`, el detector lo saltea.
    assert r2.procesados == []


def test_ingestor_rechaza_nombre_mal(db_vacia: Path, tmp_path: Path):
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    (entrada / "Algo mal.xls").write_bytes(b"x")
    r = ingestor.actualizar(entrada=entrada, db_path=db_vacia)
    assert r.procesados == []
    assert len(r.rechazados) == 1
    assert "Nombre" in r.rechazados[0]["motivo"] or "Prefijo" in r.rechazados[0]["motivo"]


def test_ingestor_registra_error_si_lector_rechaza(db_vacia: Path, tmp_path: Path):
    # Archivo con nombre válido pero contenido basura → lector tira RechazoArchivo.
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    (entrada / "Stock PMC 2026-12-02.xls").write_bytes(b"not an xls")
    r = ingestor.actualizar(entrada=entrada, db_path=db_vacia)
    assert len(r.procesados) == 1
    p = r.procesados[0]
    assert p.estado == "error"
    # La fila de `carga` quedó marcada como error
    conn = db.connect(db_vacia)
    try:
        row = conn.execute("SELECT estado, mensaje FROM carga WHERE tipo='stock_pmc';").fetchone()
        assert row["estado"] == "error"
        assert row["mensaje"]
    finally:
        conn.close()


def test_ingestor_reintenta_tras_error(db_vacia: Path, tmp_path: Path):
    """Un archivo que falló (estado='error') debe poder reintentarse si llega la misma
    muestra (o un v2 con idéntico contenido). Antes chocaba con UNIQUE(hash, tipo)."""
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    archivo = entrada / "Stock PMC 2026-12-02.xls"
    archivo.write_bytes(b"not an xls")
    r1 = ingestor.actualizar(entrada=entrada, db_path=db_vacia)
    assert r1.procesados and r1.procesados[0].estado == "error"

    # Nuevo intento con el mismo contenido: no debe romper por UNIQUE; debe reutilizar
    # la fila existente y volver a reportar 'error'. Simula el caso real donde el
    # usuario sube "… v2.xls" con idéntico contenido.
    r2 = ingestor.actualizar(entrada=entrada, db_path=db_vacia)
    assert len(r2.procesados) == 1
    assert r2.procesados[0].estado == "error"
    assert "UNIQUE" not in (r2.procesados[0].motivo or "")

    conn = db.connect(db_vacia)
    try:
        n = conn.execute("SELECT COUNT(*) FROM carga WHERE tipo='stock_pmc';").fetchone()[0]
        assert n == 1  # UPSERT: una sola fila, no duplicada.
    finally:
        conn.close()


def test_ingestor_aplica_eventos_de_cambios(db_vacia: Path, tmp_path: Path):
    cambios = tmp_path / "cambios"
    cambios.mkdir()
    (cambios / "20261214-100000_juan_x.json").write_text(json.dumps({
        "tabla": "presupuesto",
        "accion": "alta",
        "clave": {"mes": 202701, "rubro_codigo": "Bebidas"},
        "valores": {"monto": 1000.0, "estado": "CARGADO"},
        "usuario": "juan",
        "timestamp": "2026-12-14T10:00:00+00:00",
    }), encoding="utf-8")

    entrada = tmp_path / "entrada"
    entrada.mkdir()  # vacía, sin archivos

    r = ingestor.actualizar(entrada=entrada, cambios=cambios, db_path=db_vacia)
    assert r.eventos_aplicados == 1

    conn = db.connect(db_vacia)
    try:
        row = conn.execute(
            "SELECT monto FROM presupuesto WHERE mes=202701 AND rubro_codigo='Bebidas';"
        ).fetchone()
        assert row and row["monto"] == 1000.0
    finally:
        conn.close()


def test_stub_niveles_fmg_queda_ignorado(db_vacia: Path, tmp_path: Path):
    """El stub devuelve 0 filas con 'pendiente' — la carga queda estado='ignorado'."""
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    (entrada / "Niveles FMG 2026-12-14.xlsx").write_bytes(b"dummy")
    r = ingestor.actualizar(entrada=entrada, db_path=db_vacia)
    assert len(r.procesados) == 1
    assert r.procesados[0].estado == "ignorado"
