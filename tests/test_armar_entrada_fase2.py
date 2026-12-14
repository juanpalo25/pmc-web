"""Tests de las integraciones Fase 2 en `armar_entrada`:
- Conversión hábiles → corridos para Proveedores.
- Reparto del mínimo de familia FMG entre SKU asignados por venta 3m.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from pmc import db
from pmc.engine import armar_entrada

EP = dt.date(1899, 12, 30)


def _serial(d: dt.date) -> int:
    return (d - EP).days


@pytest.fixture
def db_poblada(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        # Mínimo de configuración para que armar_entrada pueda emitir el forecast/historial.
        corte = _serial(dt.date(2026, 12, 2))
        mes = _serial(dt.date(2027, 1, 1))
        conn.execute(
            "INSERT INTO param (clave, nivel, nivel_valor, valor) VALUES ('Mes PMC', 'total', '', ?);",
            (json.dumps(mes),),
        )
        conn.execute(
            "INSERT INTO param (clave, nivel, nivel_valor, valor) VALUES ('Corte de stock', 'total', '', ?);",
            (json.dumps(corte),),
        )
        conn.commit()
    finally:
        conn.close()
    return path


# ---------------------------------------------------------------------------
# Hábiles → corridos
# ---------------------------------------------------------------------------


def test_habiles_a_corridos_formula():
    f = armar_entrada._habiles_a_corridos
    assert f(5) == 7       # 5 * 7 / 5 = 7
    assert f(10) == 14
    assert f(6) == 9       # ceil(6 * 7 / 5) = ceil(8.4) = 9
    assert f(1) == 2       # ceil(1.4) = 2
    assert f(0) == 0
    assert f(None) is None


def test_proveedores_usa_habiles_si_estan(db_poblada: Path):
    conn = db.connect(db_poblada)
    try:
        conn.execute("INSERT INTO proveedor (codigo, nombre) VALUES ('PROV1', 'PROV1');")
        conn.execute("INSERT INTO proveedor (codigo, nombre) VALUES ('PROV2', 'PROV2');")
        # PROV1: solo plazo_dias (legacy del kit). PROV2: tiene plazo_habiles → se convierte.
        conn.execute(
            """
            INSERT INTO param_proveedor_cond
                (proveedor_codigo, plazo_dias, verificacion_dias, pago_terms, pago_metodo, override_app)
            VALUES ('PROV1', 15, 2, 'NET30', 'TRF', 1);
            """
        )
        conn.execute(
            """
            INSERT INTO param_proveedor_cond
                (proveedor_codigo, plazo_dias, verificacion_dias, pago_terms, pago_metodo,
                 plazo_habiles, verificacion_habiles, override_app)
            VALUES ('PROV2', 99, 99, 'NET60', 'CHEQ', 10, 2, 1);
            """
        )
        conn.commit()
    finally:
        conn.close()

    data = armar_entrada.armar(db_poblada)
    provs = {r[0]: r for r in data["Proveedores"]}
    # PROV1: usa legacy dias
    assert provs["PROV1"][1] == 15
    assert provs["PROV1"][2] == 2
    # PROV2: convertido de 10 hábiles → 14 corridos; 2 hábiles → 3 corridos (ceil 2.8)
    assert provs["PROV2"][1] == 14
    assert provs["PROV2"][2] == 3


# ---------------------------------------------------------------------------
# Reparto familias FMG X
# ---------------------------------------------------------------------------


def test_reparto_mayor_resto_proporcional():
    f = armar_entrada._reparto_mayor_resto
    # 10 unidades con pesos 50/30/20 → 5/3/2
    assert f(10, [50, 30, 20]) == [5, 3, 2]
    # 10 con pesos iguales → mayor resto reparte sobrantes
    assert sum(f(10, [1, 1, 1])) == 10
    # 0 → ceros
    assert f(0, [1, 2, 3]) == [0, 0, 0]
    # Pesos todos 0 → reparto igualitario
    assert f(6, [0, 0, 0]) == [2, 2, 2]
    assert f(5, [0, 0, 0]) == [2, 2, 1]
    # Mínimo 1 por SKU asignado si total ≥ n
    r = f(3, [100, 0, 0])
    assert min(r) >= 1
    assert sum(r) == 3


def _cargar_fmg_mock(conn, version: int, filas_sku: list[tuple],
                     filas_fam: list[tuple]) -> None:
    for sku, local in filas_sku:
        conn.execute(
            """
            INSERT INTO fmg (version, local_codigo, sku, es_generico, descripcion_generica, minimo)
            VALUES (?, ?, ?, 0, '', NULL);
            """,
            (version, local, sku),
        )
    for familia, local, minimo in filas_fam:
        conn.execute(
            """
            INSERT INTO fmg_familia (version, local_codigo, familia, minimo, descripcion_generica)
            VALUES (?, ?, ?, ?, ?);
            """,
            (version, local, familia, minimo, familia),
        )


def test_familia_sin_sku_asignados_se_omite(db_poblada: Path):
    conn = db.connect(db_poblada)
    try:
        _cargar_fmg_mock(conn,
                         version=1,
                         filas_sku=[],
                         filas_fam=[("AUTOS HOTWHEELS", "D07", 10.0)])
        conn.commit()
    finally:
        conn.close()

    data = armar_entrada.armar(db_poblada)
    # Sin SKU asignados → la familia no aparece en FMG.
    assert data["FMG"] == []


def test_familia_con_sku_asignados_reparte_por_venta_3m(db_poblada: Path):
    """Familia con mínimo 10 y 3 SKU asignados con ventas 50/30/20 → 5/3/2."""
    conn = db.connect(db_poblada)
    try:
        # Productos necesarios
        for sku in ("SKU1", "SKU2", "SKU3"):
            conn.execute(
                "INSERT INTO producto (sku, descripcion, activo) VALUES (?, ?, 1);",
                (sku, sku),
            )
        # FMG familia con mínimo 10 en D07
        _cargar_fmg_mock(conn,
                         version=1,
                         filas_sku=[],
                         filas_fam=[("AUTOS HOTWHEELS", "D07", 10.0)])
        # Asignaciones familia → SKU
        for sku in ("SKU1", "SKU2", "SKU3"):
            conn.execute(
                "INSERT INTO fmg_familia_sku (familia, sku, confirmado_por) VALUES (?, ?, 'test');",
                ("AUTOS HOTWHEELS", sku),
            )
        # Ventas en D07 en los 3 meses antes del corte (2026-09, 2026-10, 2026-11)
        for mes, (u1, u2, u3) in [(202609, (10, 10, 0)),
                                   (202610, (25, 10, 10)),
                                   (202611, (15, 10, 10))]:
            for sku, u in zip(("SKU1", "SKU2", "SKU3"), (u1, u2, u3)):
                conn.execute(
                    """
                    INSERT INTO venta_mensual (aaaamm, local_codigo, sku, unidades, facturacion)
                    VALUES (?, 'D07', ?, ?, 0);
                    """,
                    (mes, sku, u),
                )
        # Totales 3m: SKU1=50, SKU2=30, SKU3=20 → 5/3/2 para total 10
        conn.commit()
    finally:
        conn.close()

    data = armar_entrada.armar(db_poblada)
    # Esperamos 3 filas (una por SKU) con mínimos 5/3/2 y total 10
    skus_emit = {r[0]: r[2] for r in data["FMG"] if r[1] == "D07"}
    assert skus_emit == {"SKU1": 5, "SKU2": 3, "SKU3": 2}


def test_familia_sin_ventas_reparte_igualitario_con_minimo_1(db_poblada: Path):
    conn = db.connect(db_poblada)
    try:
        for sku in ("A", "B", "C"):
            conn.execute(
                "INSERT INTO producto (sku, descripcion, activo) VALUES (?, ?, 1);",
                (sku, sku),
            )
        _cargar_fmg_mock(conn, 1, [], [("X", "D07", 5.0)])
        for sku in ("A", "B", "C"):
            conn.execute(
                "INSERT INTO fmg_familia_sku (familia, sku, confirmado_por) VALUES ('X', ?, 'test');",
                (sku,),
            )
        conn.commit()
    finally:
        conn.close()

    data = armar_entrada.armar(db_poblada)
    reparto = sorted(r[2] for r in data["FMG"] if r[1] == "D07")
    # 5 entre 3 con mayor resto → 2,2,1. Suma = 5.
    assert sum(reparto) == 5
    assert reparto == [1, 2, 2]
    assert min(reparto) >= 1


def test_fmg_mezcla_sku_normales_y_familias(db_poblada: Path):
    """Las filas SKU de la versión siguen apareciendo tal cual + las de familias repartidas."""
    conn = db.connect(db_poblada)
    try:
        conn.execute("INSERT INTO producto (sku, descripcion, activo) VALUES ('S1', 's1', 1);")
        conn.execute("INSERT INTO producto (sku, descripcion, activo) VALUES ('F1', 'f1', 1);")
        # SKU normal con mínimo
        conn.execute(
            """
            INSERT INTO fmg (version, local_codigo, sku, es_generico, descripcion_generica, minimo)
            VALUES (1, 'D07', 'S1', 0, '', 7);
            """
        )
        # Familia con mínimo y 1 SKU asignado
        conn.execute(
            """
            INSERT INTO fmg_familia (version, local_codigo, familia, minimo, descripcion_generica)
            VALUES (1, 'D07', 'FAM1', 3, 'FAM1');
            """
        )
        conn.execute("INSERT INTO fmg_familia_sku (familia, sku, confirmado_por) VALUES ('FAM1', 'F1', 'test');")
        conn.commit()
    finally:
        conn.close()

    data = armar_entrada.armar(db_poblada)
    por_sku = {r[0]: r[2] for r in data["FMG"]}
    assert por_sku["S1"] == 7
    assert por_sku["F1"] == 3
