"""Test de la regla OC "no informada" (§3.3).

Escenario:
1. Cargamos un `Emitidos` con 3 líneas: OC "A" 2026-11-01 (dentro de ventana),
   OC "B" 2026-11-15 (dentro), OC "C" 2026-10-01 (dentro).
2. Fecha de corte del archivo = 2026-11-30, H_min = 2026-10-01.
   Las 3 quedan en estado 'abierta'.
3. Simulamos un archivo nuevo con corte 2026-12-14, H_min = 2026-10-15, que **no trae**
   la OC "A" (su emisión 2026-11-01 cae dentro de [2026-10-15, 2026-12-14]).
4. Resultado esperado: OC "A" → 'no_informada', OC "B" y "C" siguen 'abierta'.

Luego: si en un tercer archivo vuelve a aparecer OC "A", pasa a 'abierta' de nuevo.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from pmc import db
from pmc.ingest import cargar
from pmc.ingest.lectores import LecturaResultado


def _resultado_emitidos(fecha_corte: dt.date, filas: list[dict]) -> LecturaResultado:
    return LecturaResultado(
        tipo="emitidos",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=[],
        filas_rechazadas=0,
        resumen={},
    )


def _linea(oc: str, sku: str, destino_txt: str, fecha_emision: dt.date,
           cant_pedida: float = 10, cant_verificada: float = 0, pendiente: float = 10):
    return {
        "oc": oc, "sku": sku, "destino_txt": destino_txt,
        "fecha_emision": fecha_emision, "fecha_verificacion": None,
        "costo": 100.0, "cant_pedida": cant_pedida,
        "cant_verificada": cant_verificada, "pendiente": pendiente,
        "stock_en_destino": 0,
        "rubro_txt": "Bebidas", "proveedor_txt": "ACME SA",
        "marca_txt": "AC", "descripcion": "x",
    }


@pytest.fixture
def db_poblada(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    # Semillamos un producto para el SKU que vamos a usar (opcional; el cargador lo crea igual)
    return path


def _abrir(path: Path):
    return db.connect(path)


def _carga_id(conn, archivo: str = "test", hash_: str = "h1") -> int:
    cur = conn.execute(
        "INSERT INTO carga (tipo, archivo, hash_sha256, estado) VALUES ('emitidos', ?, ?, 'ok');",
        (archivo, hash_),
    )
    return cur.lastrowid


def test_regla_no_informada_marca_las_que_faltan(db_poblada: Path):
    conn = _abrir(db_poblada)
    try:
        # 1) Primera carga: 3 OCs dentro de [2026-10-01, 2026-11-30]
        cid1 = _carga_id(conn, "e1", "h1")
        r1 = _resultado_emitidos(
            dt.date(2026, 11, 30),
            [
                _linea("A", "sku1", "AEP", dt.date(2026, 11, 1)),
                _linea("B", "sku2", "AEP", dt.date(2026, 11, 15)),
                _linea("C", "sku3", "AEP", dt.date(2026, 10, 1)),
            ],
        )
        res1 = cargar.cargar("emitidos", r1, conn, cid1)
        conn.commit()
        assert res1["insertadas"] == 3
        assert res1["no_informadas"] == 0

        estados = {r["oc"]: r["estado"]
                   for r in conn.execute("SELECT oc, estado FROM oc_linea;")}
        assert estados == {"A": "abierta", "B": "abierta", "C": "abierta"}

        # 2) Segunda carga: fecha corte 2026-12-14, H_min 2026-10-15. Trae B y C pero NO A.
        cid2 = _carga_id(conn, "e2", "h2")
        r2 = _resultado_emitidos(
            dt.date(2026, 12, 14),
            [
                _linea("B", "sku2", "AEP", dt.date(2026, 11, 15)),
                _linea("C", "sku3", "AEP", dt.date(2026, 10, 15)),  # emisión ∈ ventana
            ],
        )
        res2 = cargar.cargar("emitidos", r2, conn, cid2)
        conn.commit()
        assert res2["no_informadas"] == 1, f"Debería haber 1 no_informada, hubo {res2}"

        estados = {r["oc"]: r["estado"]
                   for r in conn.execute("SELECT oc, estado FROM oc_linea;")}
        assert estados == {"A": "no_informada", "B": "abierta", "C": "abierta"}

        # Historial registra el cambio
        hist = conn.execute(
            "SELECT oc, valor_nuevo FROM oc_linea_hist WHERE oc = 'A';"
        ).fetchall()
        assert any(h["valor_nuevo"] == "no_informada" for h in hist)
    finally:
        conn.close()


def test_regla_no_informada_no_toca_lineas_fuera_de_ventana(db_poblada: Path):
    conn = _abrir(db_poblada)
    try:
        # Inicial: una OC vieja con emisión 2026-06-01 (fuera de la ventana futura).
        cid0 = _carga_id(conn, "e0", "h0")
        r0 = _resultado_emitidos(
            dt.date(2026, 8, 31),
            [_linea("X", "skuX", "AEP", dt.date(2026, 6, 1))],
        )
        cargar.cargar("emitidos", r0, conn, cid0)
        conn.commit()

        # Nueva carga: fecha corte 2026-12-14, H_min = 2026-10-15.
        # La OC X (emisión 2026-06-01) está FUERA de [2026-10-15, 2026-12-14],
        # entonces NO pasa a 'no_informada' aunque no venga en el archivo.
        cid1 = _carga_id(conn, "e1", "h1")
        r1 = _resultado_emitidos(
            dt.date(2026, 12, 14),
            [_linea("Y", "skuY", "AEP", dt.date(2026, 10, 20))],  # define H_min = 2026-10-20
        )
        cargar.cargar("emitidos", r1, conn, cid1)
        conn.commit()

        estados = {r["oc"]: r["estado"]
                   for r in conn.execute("SELECT oc, estado FROM oc_linea;")}
        assert estados["X"] == "abierta"  # queda tal cual
        assert estados["Y"] == "abierta"
    finally:
        conn.close()


def test_oc_reaparece_vuelve_a_abierta(db_poblada: Path):
    conn = _abrir(db_poblada)
    try:
        # 1) Carga que deja A en 'no_informada' indirectamente.
        cid1 = _carga_id(conn, "e1", "h1")
        cargar.cargar("emitidos", _resultado_emitidos(
            dt.date(2026, 11, 30),
            [_linea("A", "sku1", "AEP", dt.date(2026, 11, 1))],
        ), conn, cid1)
        conn.commit()

        cid2 = _carga_id(conn, "e2", "h2")
        cargar.cargar("emitidos", _resultado_emitidos(
            dt.date(2026, 12, 14),
            [_linea("B", "sku2", "AEP", dt.date(2026, 10, 20))],  # H_min 2026-10-20 → A ∈ ventana
        ), conn, cid2)
        conn.commit()

        estados = {r["oc"]: r["estado"] for r in conn.execute("SELECT oc, estado FROM oc_linea;")}
        assert estados["A"] == "no_informada"

        # 3) En una carga posterior, A vuelve a aparecer.
        cid3 = _carga_id(conn, "e3", "h3")
        cargar.cargar("emitidos", _resultado_emitidos(
            dt.date(2026, 12, 14),
            [
                _linea("A", "sku1", "AEP", dt.date(2026, 11, 1)),
                _linea("B", "sku2", "AEP", dt.date(2026, 10, 20)),
            ],
        ), conn, cid3)
        conn.commit()

        estados = {r["oc"]: r["estado"] for r in conn.execute("SELECT oc, estado FROM oc_linea;")}
        assert estados["A"] == "abierta"
    finally:
        conn.close()
