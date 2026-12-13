"""Smoke tests para el esquema SQLite."""
from __future__ import annotations

from pathlib import Path

import pytest

from pmc import db

TABLAS_ESPERADAS = {
    "schema_version",
    "local", "rubro", "proveedor", "marca", "producto",
    "map_local", "map_rubro", "map_proveedor",
    "carga",
    "stock_foto", "oc_linea", "oc_linea_hist", "venta_mensual",
    "forecast_version", "forecast", "forecast_ajuste",
    "fmg", "lead_time_oc", "ingreso_buffer", "envio_sucursal",
    "param", "param_log", "param_proveedor_cond", "param_oc_ajuste",
    "cobertura_rubro_prov",
    "esenciales", "lanzamientos", "acciones", "pago_especial",
    "marcas_sin_reposicion", "presupuesto",
    "corrida", "resultado",
}


def test_migrar_desde_cero_crea_todas_las_tablas(tmp_path: Path) -> None:
    db_path = tmp_path / "test.sqlite"
    aplicadas = db.migrar(db_path)
    assert aplicadas, "Debe haber aplicado al menos una migración"

    conn = db.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%';"
        ).fetchall()
        existentes = {r["name"] for r in rows}
        faltantes = TABLAS_ESPERADAS - existentes
        assert not faltantes, f"Tablas faltantes: {sorted(faltantes)}"
    finally:
        conn.close()


def test_migrar_es_idempotente(tmp_path: Path) -> None:
    db_path = tmp_path / "test.sqlite"
    primeras = db.migrar(db_path)
    segundas = db.migrar(db_path)
    assert primeras, "Primera corrida debe aplicar algo"
    assert segundas == [], f"Segunda corrida debería ser noop, aplicó {segundas}"


def test_seed_catalogos(tmp_path: Path) -> None:
    db_path = tmp_path / "test.sqlite"
    db.migrar(db_path)
    conn = db.connect(db_path)
    try:
        locales = {r["codigo"] for r in conn.execute("SELECT codigo FROM local;")}
        assert {"D07", "D10", "D14", "D20", "D25", "D30", "D35", "BOD", "B21"} <= locales

        rubros = {r["codigo"] for r in conn.execute("SELECT codigo FROM rubro;")}
        assert len(rubros) == 11
        assert "Cosmetica" in rubros

        # Mapeo del kit (con tilde → sin tilde)
        row = conn.execute(
            "SELECT rubro_codigo FROM map_rubro WHERE texto_externo = ? AND fuente = 'kit';",
            ("Cosmética",),
        ).fetchone()
        assert row and row["rubro_codigo"] == "Cosmetica"

        # Mapeo de local de ventas
        row = conn.execute(
            "SELECT local_codigo FROM map_local WHERE texto_externo = ? AND fuente = 'ventas';",
            ("AEP - Aeroparque",),
        ).fetchone()
        assert row and row["local_codigo"] == "D07"
    finally:
        conn.close()


def test_foreign_keys_estan_activas(tmp_path: Path) -> None:
    db_path = tmp_path / "test.sqlite"
    db.migrar(db_path)
    conn = db.connect(db_path)
    try:
        assert conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
        # Insertar un producto con rubro inexistente debería fallar.
        with pytest.raises(Exception):
            conn.execute(
                "INSERT INTO producto (sku, rubro_codigo) VALUES ('X', 'RubroQueNoExiste');"
            )
            conn.commit()
    finally:
        conn.close()
