"""Tests de las consultas que alimentan las páginas de la app.

La UI Streamlit se prueba manualmente (ver docs/testing_manual_fase3.md); acá
cubrimos las funciones que la UI invoca, que son SQL puro y determinísticas.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from pmc import db
from pmc.app import consultas

EP = dt.date(1899, 12, 30)


def _ser(d: dt.date) -> int:
    return (d - EP).days


@pytest.fixture
def db_poblada(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        # Productos: uno sin costo (activo), otro con costo, uno inactivo sin costo.
        conn.execute(
            "INSERT INTO producto (sku, descripcion, rubro_codigo, modalidad, activo, costo) "
            "VALUES ('A', 'sinA', 'Bebidas', 'Sin clasificar', 1, NULL);"
        )
        conn.execute(
            "INSERT INTO producto (sku, descripcion, rubro_codigo, modalidad, activo, costo) "
            "VALUES ('B', 'conB', 'Bebidas', 'Compra', 1, 100);"
        )
        conn.execute(
            "INSERT INTO producto (sku, descripcion, rubro_codigo, modalidad, activo, costo) "
            "VALUES ('C', 'inactC', 'Bebidas', 'Sin clasificar', 0, NULL);"
        )

        # Cargas: 1 ok reciente, 1 error reciente, 1 ok vieja.
        conn.execute(
            "INSERT INTO carga (tipo, archivo, hash_sha256, fecha_corte, estado, filas_ok, ts_ejecucion) "
            "VALUES ('stock_pmc', 'C:/foo/Stock PMC 2026-12-14.xls', 'h1', ?, 'ok', 100, datetime('now'));",
            (_ser(dt.date(2026, 12, 14)),),
        )
        conn.execute(
            "INSERT INTO carga (tipo, archivo, hash_sha256, fecha_corte, estado, mensaje, ts_ejecucion) "
            "VALUES ('emitidos', '/x/Emitidos vs Entregado PMC 2026-12-14.xls', 'h2', NULL, 'error', 'Hoja vacía', datetime('now'));"
        )
        conn.execute(
            "INSERT INTO carga (tipo, archivo, hash_sha256, estado, filas_ok, ts_ejecucion) "
            "VALUES ('ventas', 'Ventas PMC 2026-11-01.xlsx', 'h3', 'ok', 500, datetime('now','-30 days'));"
        )

        # OC: 1 abierta, 1 no_informada, 1 confirmar sin fecha
        for oc, estado, confirmar, reest in [
            ("OC1", "abierta", 0, None),
            ("OC2", "no_informada", 0, None),
            ("OC3", "abierta", 1, None),
            ("OC4", "abierta", 1, _ser(dt.date(2027, 1, 15))),  # ya tiene fecha, no cuenta
        ]:
            conn.execute(
                "INSERT INTO oc_linea "
                "(oc, sku, destino, fecha_oc, cantidad_pedida, pendiente, costo, estado, confirmar, fecha_reestimada) "
                "VALUES (?, 'A', 'D07', ?, 10, 10, 50, ?, ?, ?);",
                (oc, _ser(dt.date(2026, 11, 1)), estado, confirmar, reest),
            )

        # Corrida
        conn.execute(
            "INSERT INTO corrida (mes_pmc, fecha_corte, estado, fin) VALUES (46388, 46358, 'ok', datetime('now'));"
        )

        # Familias FMG: una sin SKU asignados, otra con.
        conn.execute(
            "INSERT INTO fmg_familia (version, local_codigo, familia, minimo, descripcion_generica) "
            "VALUES (1, 'D07', 'FAM_SIN', 5, 'sin');"
        )
        conn.execute(
            "INSERT INTO fmg_familia (version, local_codigo, familia, minimo, descripcion_generica) "
            "VALUES (1, 'D07', 'FAM_CON', 3, 'con');"
        )
        conn.execute(
            "INSERT INTO fmg_familia_sku (familia, sku, confirmado_por) VALUES ('FAM_CON', 'A', 'test');"
        )

        # Un evento aplicado
        conn.execute("INSERT INTO evento_aplicado (archivo) VALUES ('abc.json');")

        conn.commit()
    finally:
        conn.close()
    return path


# ---------------------------------------------------------------------------
# resumen_estado
# ---------------------------------------------------------------------------


def test_resumen_estado_contadores(db_poblada):
    conn = db.connect(db_poblada)
    try:
        r = consultas.resumen_estado(conn)
        assert r["corridas_total"] == 1
        assert r["ultima_corrida"]["id"] == 1
        assert r["cargas_total"] == 3
        assert r["cargas_ok_7d"] == 1      # la vieja no cuenta
        assert r["cargas_error_7d"] == 1
        assert r["oc_abiertas"] == 3       # OC1, OC3, OC4
        assert r["oc_no_informadas"] == 1
        assert r["oc_confirmar"] == 1      # OC3 (OC4 tiene fecha)
        assert r["productos"] == 3
        assert r["sku_sin_clasificar"] == 2  # A y C
        assert r["eventos_aplicados"] == 1
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Cargas
# ---------------------------------------------------------------------------


def test_listado_cargas_orden_y_campos(db_poblada):
    conn = db.connect(db_poblada)
    try:
        filas = consultas.listado_cargas(conn, limite=10)
        assert len(filas) == 3
        # Orden desc por id
        assert filas[0]["tipo"] == "ventas"      # id más alto = la más reciente INSERTada
        # Nombre de archivo sin ruta
        archivos = [f["archivo_nombre"] for f in filas]
        assert "Stock PMC 2026-12-14.xls" in archivos
        assert "Emitidos vs Entregado PMC 2026-12-14.xls" in archivos
        # Conversión de fecha_corte a ISO
        stock = next(f for f in filas if f["tipo"] == "stock_pmc")
        assert stock["fecha_corte_iso"] == "2026-12-14"
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Calidad
# ---------------------------------------------------------------------------


def test_sku_sin_costo_filtra_activos(db_poblada):
    conn = db.connect(db_poblada)
    try:
        filas = consultas.sku_sin_costo(conn)
        skus = {f["sku"] for f in filas}
        assert skus == {"A"}  # B tiene costo, C está inactivo
    finally:
        conn.close()


def test_oc_no_informadas(db_poblada):
    conn = db.connect(db_poblada)
    try:
        filas = consultas.oc_no_informadas(conn)
        assert [f["oc"] for f in filas] == ["OC2"]
        # Fecha serializada
        assert filas[0]["fecha_oc_iso"] == "2026-11-01"
        # Monto pendiente = pendiente * costo
        assert filas[0]["monto_pendiente"] == 10 * 50
    finally:
        conn.close()


def test_oc_confirmar_sin_reestimada(db_poblada):
    conn = db.connect(db_poblada)
    try:
        filas = consultas.oc_confirmar_sin_reestimada(conn)
        assert [f["oc"] for f in filas] == ["OC3"]  # OC4 queda afuera (tiene fecha)
    finally:
        conn.close()


def test_familias_sin_sku(db_poblada):
    conn = db.connect(db_poblada)
    try:
        filas = consultas.familias_sin_sku(conn)
        assert len(filas) == 1
        assert filas[0]["familia"] == "FAM_SIN"
        assert filas[0]["sku_asignados"] == 0
    finally:
        conn.close()


def test_resumen_calidad_badges(db_poblada):
    conn = db.connect(db_poblada)
    try:
        r = consultas.resumen_calidad(conn)
        assert r == {
            "sku_sin_costo": 1,
            "oc_no_informadas": 1,
            "oc_confirmar": 1,
            "familias_sin_sku": 1,
        }
    finally:
        conn.close()


def test_base_vacia_no_rompe(tmp_path: Path):
    """Sin datos, las consultas devuelven estructuras consistentes."""
    path = tmp_path / "vacia.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        assert consultas.resumen_estado(conn)["cargas_total"] == 0
        assert consultas.listado_cargas(conn) == []
        assert consultas.sku_sin_costo(conn) == []
        assert consultas.oc_no_informadas(conn) == []
        assert consultas.familias_sin_sku(conn) == []
        r = consultas.resumen_calidad(conn)
        assert all(v == 0 for v in r.values())
    finally:
        conn.close()
