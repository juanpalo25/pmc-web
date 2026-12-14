"""Tests de las consultas que alimentan las páginas Parámetros, Historial y Corridas."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pmc import db
from pmc.app import consultas


@pytest.fixture
def db_corridas(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        # 2 corridas con bloques PMC conocidos
        for cid, mes, bloques in [
            (None, 202701, [
                (0, ["ACME", "M1", 10.0, 5, 46388, 46400, "", "", "Bebidas", "L1", "Compra", "Mes PMC", "fuente"]),
                (1, ["ACME", "M2", 20.0, 3, 46388, 46400, "", "", "Bebidas", "L2", "Compra", "Mes PMC", "fuente"]),
            ]),
            (None, 202702, [
                (0, ["ACME", "M1", 10.0, 7, 46419, 46430, "", "", "Bebidas", "L1", "Compra", "Mes PMC", "fuente"]),
                (1, ["BAR",  "M3", 15.0, 2, 46419, 46430, "", "", "Comestibles", "L3", "Compra", "Mes PMC", "fuente"]),
                (2, ["BAR",  "M4", 5.0, 10, 46419, 46430, "", "", "Comestibles", "L4", "Consignacion", "Mes PMC", "fuente"]),
            ]),
        ]:
            conn.execute(
                "INSERT INTO corrida (mes_pmc, fecha_corte, estado, fin) VALUES (?, 46358, 'ok', datetime('now'));",
                (mes,),
            )
            corrida_id = conn.execute("SELECT last_insert_rowid();").fetchone()[0]
            for orden, fila in bloques:
                conn.execute(
                    "INSERT INTO resultado (corrida_id, bloque, orden, valores_json) VALUES (?, 'PMC', ?, ?);",
                    (corrida_id, orden, json.dumps(fila)),
                )

        # Cambio_log con 2 usuarios distintos y 2 tablas
        for ts, usuario, tabla, accion in [
            ("2026-12-01T10:00:00+00:00", "juan", "cobertura_rubro_prov", "alta"),
            ("2026-12-02T10:00:00+00:00", "jefe", "presupuesto", "modificacion"),
            ("2026-12-03T10:00:00+00:00", "juan", "presupuesto", "modificacion"),
        ]:
            conn.execute(
                "INSERT INTO cambio_log (archivo, tabla, accion, clave_json, valores_json, usuario, ts_evento) "
                "VALUES (?, ?, ?, '{}', '{}', ?, ?);",
                (f"log-{ts}.json", tabla, accion, usuario, ts),
            )

        conn.commit()
    finally:
        conn.close()
    return path


# ---------------------------------------------------------------------------
# Totales y comparación de corridas
# ---------------------------------------------------------------------------


def test_totales_corrida_suma_bloque_pmc(db_corridas):
    conn = db.connect(db_corridas)
    try:
        # Corrida 1: 10*5 + 20*3 = 110 monto, 8 unidades, 2 líneas
        t = consultas.totales_corrida(conn, 1)
        assert t["monto"] == 110.0
        assert t["unidades"] == 8
        assert t["lineas"] == 2
        # Corrida 2: 10*7 + 15*2 + 5*10 = 150 monto, 19 unidades, 3 líneas
        t2 = consultas.totales_corrida(conn, 2)
        assert t2["monto"] == 150.0
        assert t2["unidades"] == 19
        assert t2["lineas"] == 3
    finally:
        conn.close()


def test_comparar_corridas_deltas(db_corridas):
    conn = db.connect(db_corridas)
    try:
        c = consultas.comparar_corridas(conn, 1, 2)
        assert c["delta_monto"] == 40.0       # 150 - 110
        assert c["delta_unidades"] == 11      # 19 - 8
        assert c["delta_lineas"] == 1
    finally:
        conn.close()


def test_marcar_referencia(db_corridas):
    conn = db.connect(db_corridas)
    try:
        consultas.marcar_referencia(conn, 2, True)
        row = conn.execute("SELECT es_referencia FROM corrida WHERE id = 2;").fetchone()
        assert row["es_referencia"] == 1
        consultas.marcar_referencia(conn, 2, False)
        row = conn.execute("SELECT es_referencia FROM corrida WHERE id = 2;").fetchone()
        assert row["es_referencia"] == 0
    finally:
        conn.close()


def test_corridas_lista_incluye_lineas_pmc(db_corridas):
    conn = db.connect(db_corridas)
    try:
        filas = consultas.corridas_lista(conn)
        assert len(filas) == 2
        d = {f["id"]: f for f in filas}
        assert d[1]["lineas_pmc"] == 2
        assert d[2]["lineas_pmc"] == 3
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# cambio_log
# ---------------------------------------------------------------------------


def test_cambio_log_sin_filtros(db_corridas):
    conn = db.connect(db_corridas)
    try:
        filas = consultas.cambio_log(conn)
        assert len(filas) == 3
        # Orden desc por ts_evento
        assert filas[0]["ts_evento"] > filas[-1]["ts_evento"]
    finally:
        conn.close()


def test_cambio_log_filtro_usuario(db_corridas):
    conn = db.connect(db_corridas)
    try:
        filas = consultas.cambio_log(conn, usuario="juan")
        assert len(filas) == 2
        assert all(f["usuario"] == "juan" for f in filas)
    finally:
        conn.close()


def test_cambio_log_filtro_tabla(db_corridas):
    conn = db.connect(db_corridas)
    try:
        filas = consultas.cambio_log(conn, tabla="presupuesto")
        assert len(filas) == 2
        assert all(f["tabla"] == "presupuesto" for f in filas)
    finally:
        conn.close()


def test_cambio_log_filtros_combinados(db_corridas):
    conn = db.connect(db_corridas)
    try:
        filas = consultas.cambio_log(conn, usuario="jefe", tabla="presupuesto")
        assert len(filas) == 1
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Catálogos para los formularios
# ---------------------------------------------------------------------------


def test_catalogos_para_formularios(db_corridas):
    conn = db.connect(db_corridas)
    try:
        locales = consultas.locales_codigos(conn)
        rubros = consultas.rubros_codigos(conn)
        assert "D07" in locales and "D10" in locales
        assert "Bebidas" in rubros and "Cosmetica" in rubros
        # Proveedores vacío en DB fresca
        assert isinstance(consultas.proveedores_codigos(conn), list)
    finally:
        conn.close()
