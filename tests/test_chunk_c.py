"""Tests del cierre de Fase 3: overrides de escenario, export Excel, sugerencias
de familia y consultas de resultados.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pmc import db
from pmc.app import bloques as bloques_mod
from pmc.app import consultas
from pmc.engine import armar_entrada
from pmc.export import excel as excel_export


# ---------------------------------------------------------------------------
# armar_entrada: overrides de escenario
# ---------------------------------------------------------------------------


@pytest.fixture
def db_rubros(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        # Mínimo de Configuracion para que _hoja_pendientes/_hoja_fmg no revienten.
        conn.execute(
            "INSERT INTO param (clave, nivel, nivel_valor, valor) VALUES ('Mes PMC','total','',?);",
            (json.dumps(46388),),
        )
        conn.execute(
            "INSERT INTO param (clave, nivel, nivel_valor, valor) VALUES ('Corte de stock','total','',?);",
            (json.dumps(46358),),
        )
        # Cargar params por rubro (meses_cobertura = 2) para cada rubro semilla.
        for r in conn.execute("SELECT codigo FROM rubro;"):
            conn.execute(
                "INSERT INTO param (clave, nivel, nivel_valor, valor) VALUES ('meses_cobertura','rubro',?,?);",
                (r["codigo"], json.dumps(2.0)),
            )
        conn.commit()
    finally:
        conn.close()
    return path


def test_override_meses_cobertura_afecta_todos_los_rubros(db_rubros):
    data = armar_entrada.armar(db_rubros, meses_cobertura_total=4.5)
    # Todos los rubros emiten meses=4.5
    for fila in data["Rubros"]:
        assert fila[1] == 4.5


def test_sin_override_usa_valor_db(db_rubros):
    data = armar_entrada.armar(db_rubros)
    for fila in data["Rubros"]:
        assert fila[1] == 2.0


def test_ignorar_confirmar_emite_No_en_pendientes(db_rubros):
    """Inserto una OC con confirmar=1; con el toggle, se emite 'No'."""
    conn = db.connect(db_rubros)
    try:
        conn.execute("INSERT INTO proveedor (codigo, nombre) VALUES ('PROV', 'PROV');")
        conn.execute(
            "INSERT INTO producto (sku, descripcion, rubro_codigo, proveedor_codigo, modalidad, activo, costo) "
            "VALUES ('SKU1', 'x', 'Bebidas', 'PROV', 'Compra', 1, 100);"
        )
        conn.execute(
            """
            INSERT INTO oc_linea
                (oc, sku, destino, fecha_oc, cantidad_pedida, pendiente,
                 proveedor_codigo, confirmar, estado, origen)
            VALUES ('OC1', 'SKU1', 'D07', 46300, 10, 10, 'PROV', 1, 'abierta', 'migracion_pendientes');
            """
        )
        conn.commit()
    finally:
        conn.close()

    sin_toggle = armar_entrada.armar(db_rubros)
    con_toggle = armar_entrada.armar(db_rubros, ignorar_confirmar=True)

    # Columna 12 (idx) = confirmar_Si/No
    pend_sin = sin_toggle["Pendientes"]
    pend_con = con_toggle["Pendientes"]
    assert any(fila[12] == "Sí" for fila in pend_sin), "Default: emite Sí si confirmar=1"
    assert all(fila[12] == "No" for fila in pend_con), "Con toggle: todas en No"


# ---------------------------------------------------------------------------
# Export Excel
# ---------------------------------------------------------------------------


@pytest.fixture
def db_con_corrida(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        conn.execute(
            "INSERT INTO corrida (mes_pmc, fecha_corte, estado, fin, nota) "
            "VALUES (202701, 46358, 'ok', datetime('now'), 'Test');"
        )
        cid = conn.execute("SELECT last_insert_rowid();").fetchone()[0]
        for orden, fila in enumerate([
            ["ACME", "M1", 10, 5, 46388, 46400, "", "", "Bebidas", "L1", "Compra", "Mes PMC", "fuente"],
            ["ACME", "M2", 20, 3, 46388, 46400, "", "", "Bebidas", "L2", "Compra", "Mes PMC", "fuente"],
        ]):
            conn.execute(
                "INSERT INTO resultado (corrida_id, bloque, orden, valores_json) VALUES (?, 'PMC', ?, ?);",
                (cid, orden, json.dumps(fila)),
            )
        for orden, fila in enumerate([
            ["Maestro", "SKU1", "Costo ausente o invalido"],
            ["Forecast", "Bebidas", "Rubro sin parametro"],
        ]):
            conn.execute(
                "INSERT INTO resultado (corrida_id, bloque, orden, valores_json) VALUES (?, 'Alertas', ?, ?);",
                (cid, orden, json.dumps(fila)),
            )
        conn.commit()
    finally:
        conn.close()
    return path


def test_exportar_corrida_genera_xlsx_con_hojas(db_con_corrida):
    from openpyxl import load_workbook
    import io
    conn = db.connect(db_con_corrida)
    try:
        corrida_id = conn.execute("SELECT id FROM corrida;").fetchone()["id"]
        blob = excel_export.exportar_corrida(conn, int(corrida_id))
    finally:
        conn.close()

    # Abrimos el .xlsx desde bytes
    wb = load_workbook(io.BytesIO(blob), read_only=True)
    try:
        # Resumen + todos los bloques del catálogo
        assert "Resumen" in wb.sheetnames
        for b in bloques_mod.ORDEN_BLOQUES:
            assert b[:31] in wb.sheetnames, f"falta hoja {b}"
        # Hoja PMC tiene 1 header + 2 filas de datos
        ws = wb["PMC"]
        rows = list(ws.iter_rows(values_only=True))
        assert rows[0] == tuple(bloques_mod.BLOQUES["PMC"])
        assert len(rows) == 3
        # Hoja Alertas también
        rows_a = list(wb["Alertas"].iter_rows(values_only=True))
        assert rows_a[0] == tuple(bloques_mod.BLOQUES["Alertas"])
        assert len(rows_a) == 3
    finally:
        wb.close()


def test_exportar_corrida_tiene_estilo(db_con_corrida):
    """Verifica que el .xlsx trae freeze panes, autofilter, header estilado y
    formato numérico en columnas de moneda / fecha."""
    from openpyxl import load_workbook
    import io
    conn = db.connect(db_con_corrida)
    try:
        corrida_id = conn.execute("SELECT id FROM corrida;").fetchone()["id"]
        blob = excel_export.exportar_corrida(conn, int(corrida_id))
    finally:
        conn.close()

    wb = load_workbook(io.BytesIO(blob))
    try:
        ws = wb["PMC"]
        # Freeze panes activo
        assert ws.freeze_panes == "A2"
        # AutoFilter cubre todo el rango
        assert ws.auto_filter.ref is not None
        # Header estilado: negrita + fill no vacío
        h = ws.cell(row=1, column=1)
        assert h.font.bold is True
        assert h.fill.fgColor.rgb and h.fill.fgColor.rgb.upper().endswith("1F4E78")
        # Formato moneda en "Monto a costo" (col 3 del bloque PMC)
        headers_pmc = [c.value for c in ws[1]]
        col_monto = headers_pmc.index("Monto a costo") + 1
        assert '"$"' in ws.cell(row=2, column=col_monto).number_format
        # Formato fecha en "Emisión estimada"
        col_fecha = headers_pmc.index("Emisión estimada") + 1
        assert "DD" in ws.cell(row=2, column=col_fecha).number_format.upper()

        # Hoja Resumen también tiene header estilado
        ws_r = wb["Resumen"]
        assert ws_r.cell(row=1, column=1).font.bold is True
    finally:
        wb.close()


def test_exportar_corrida_inexistente(tmp_path):
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        with pytest.raises(ValueError):
            excel_export.exportar_corrida(conn, 9999)
    finally:
        conn.close()


def test_exportar_a_path(tmp_path, db_con_corrida):
    salida = tmp_path / "out.xlsx"
    conn = db.connect(db_con_corrida)
    try:
        corrida_id = conn.execute("SELECT id FROM corrida;").fetchone()["id"]
        data = excel_export.exportar_corrida(conn, int(corrida_id), salida)
    finally:
        conn.close()
    assert salida.exists()
    assert salida.read_bytes() == data


# ---------------------------------------------------------------------------
# Consultas de bloques
# ---------------------------------------------------------------------------


def test_bloques_disponibles(db_con_corrida):
    conn = db.connect(db_con_corrida)
    try:
        corrida_id = conn.execute("SELECT id FROM corrida;").fetchone()["id"]
        disp = consultas.bloques_disponibles(conn, int(corrida_id))
        assert disp.get("PMC") == 2
        assert disp.get("Alertas") == 2
    finally:
        conn.close()


def test_bloque_corrida_devuelve_filas_originales(db_con_corrida):
    conn = db.connect(db_con_corrida)
    try:
        corrida_id = conn.execute("SELECT id FROM corrida;").fetchone()["id"]
        filas = consultas.bloque_corrida(conn, int(corrida_id), "PMC")
        assert len(filas) == 2
        assert filas[0][0] == "ACME"
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Sugerencias de familia
# ---------------------------------------------------------------------------


@pytest.fixture
def db_familias(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    conn = db.connect(path)
    try:
        # Productos con marca y descripción
        productos = [
            ("1", "Pack 10 Autos Hot Wheels Blister", "Jugueteria", "ACME", "HOTWHEELS"),
            ("2", "Hot Wheels Monster Truck",         "Jugueteria", "ACME", "HOTWHEELS"),
            ("3", "Barbie Casa Dream",                 "Jugueteria", "ACME", "BARBIE"),
            ("4", "Botella térmica Contigo Blue",     "Deportes",   "ACME", "CONTIGO"),
        ]
        for sku, desc, rubro, prov, marca in productos:
            conn.execute("INSERT OR IGNORE INTO proveedor (codigo, nombre) VALUES (?, ?);", (prov, prov))
            conn.execute("INSERT OR IGNORE INTO marca (codigo, nombre) VALUES (?, ?);", (marca, marca))
            conn.execute(
                "INSERT INTO producto (sku, descripcion, rubro_codigo, proveedor_codigo, marca_codigo, "
                "modalidad, activo, costo) VALUES (?, ?, ?, ?, ?, 'Compra', 1, 100);",
                (sku, desc, rubro, prov, marca),
            )
        # Familia AUTOS HOTWHEELS
        conn.execute(
            "INSERT INTO fmg_familia (version, local_codigo, familia, minimo, descripcion_generica) "
            "VALUES (1, 'D07', 'AUTOS HOTWHEELS', 5, 'AUTOS HOTWHEELS');"
        )
        # SKU 3 ya asignado a OTRA familia → no debe aparecer en sugerencias
        conn.execute(
            "INSERT INTO fmg_familia (version, local_codigo, familia, minimo, descripcion_generica) "
            "VALUES (1, 'D07', 'MUNECAS', 3, 'MUNECAS');"
        )
        conn.execute(
            "INSERT INTO fmg_familia_sku (familia, sku, confirmado_por) VALUES ('MUNECAS', '3', 'test');"
        )
        conn.commit()
    finally:
        conn.close()
    return path


def test_sugerir_prioriza_matches_de_marca(db_familias):
    conn = db.connect(db_familias)
    try:
        sugs = consultas.sugerir_sku_para_familia(conn, "AUTOS HOTWHEELS",
                                                    "AUTOS HOTWHEELS BLISTER")
        skus = [s["sku"] for s in sugs]
        # SKU 1 y 2 matchean por marca HOTWHEELS (score alto).
        # SKU 3 asignado a otra familia → excluido.
        assert "1" in skus and "2" in skus
        assert "3" not in skus
        # Primeros en score deberían ser los de marca match
        assert sugs[0]["score"] >= 3
    finally:
        conn.close()


def test_sugerir_sin_tokens_devuelve_vacio(db_familias):
    conn = db.connect(db_familias)
    try:
        assert consultas.sugerir_sku_para_familia(conn, "", "") == []
    finally:
        conn.close()


def test_familias_pendientes_lista_todo(db_familias):
    conn = db.connect(db_familias)
    try:
        filas = consultas.familias_pendientes(conn)
        # 2 familias en la versión 1
        assert len(filas) == 2
        familias = {f["familia"] for f in filas}
        assert familias == {"AUTOS HOTWHEELS", "MUNECAS"}
    finally:
        conn.close()
