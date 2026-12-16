"""Tests de lectores contra las muestras reales (skip si no están).

Cada lector se valida contra el archivo de `referencia/muestras/`:
- Estructura mínima esperada.
- Número de filas razonable.
- Campos clave bien tipados.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

MUE = Path("referencia/muestras")
CORTE = dt.date(2026, 12, 14)


def _require(nombre: str) -> Path:
    path = MUE / nombre
    if not path.exists():
        pytest.skip(f"Falta la muestra {nombre}")
    return path


def test_stock_pmc_contra_muestra():
    from pmc.ingest.lectores import stock_pmc
    r = stock_pmc.leer(_require("Stock PMC.xls"), CORTE)
    assert r.tipo == "stock_pmc"
    assert r.filas, "esperaba al menos 1 fila"
    assert len(r.filas) > 10_000
    # Se queda con 9 ubicaciones útiles
    assert set(r.resumen["ubicaciones"]) == {"BOD", "B21", "D07", "D10", "D14", "D20", "D25", "D30", "D35"}
    # Primera fila tiene lo esperado
    f = r.filas[0]
    assert f["sku"] and f["cantidad"] > 0 and f["ubicacion"] in r.resumen["ubicaciones"]


def test_stock_bod_contra_muestra():
    from pmc.ingest.lectores import stock_bod
    r = stock_bod.leer(_require("Bod - Stock por estado de deposito PMC.xls"), CORTE)
    assert r.tipo == "stock_bod"
    assert len(r.filas) > 10_000
    assert set(r.resumen["ubicaciones"]) == {"BOD", "B21", "D07", "D10", "D14", "D20", "D25", "D30", "D35"}


def test_ventas_contra_muestra():
    from pmc.ingest.lectores import ventas
    r = ventas.leer(_require("Ventas PMC.xlsx"), CORTE)
    assert r.tipo == "ventas"
    assert r.resumen["formato"] == "historico"
    assert len(r.filas) > 100_000
    assert len(r.resumen["meses"]) == 13
    # Mes parcial = diciembre 2026
    parcial = [f for f in r.filas if f["es_mes_parcial"]]
    assert all(f["aaaamm"] == 202612 for f in parcial)


def test_ventas_semanal_contra_muestra():
    from pmc.ingest.lectores import ventas
    r = ventas.leer(_require("Ventas PMC semanal.xls"), CORTE)
    assert r.tipo == "ventas"
    assert r.resumen["formato"] == "semanal"
    assert r.resumen["meses"] == [202612]
    assert r.resumen["mes_parcial"] == 202612
    assert all(f["es_mes_parcial"] == 1 and f["aaaamm"] == 202612 for f in r.filas)
    # Totales contra la fila "Suma" del archivo (75.235 u / 2.981.285.982,93).
    tot_u = sum(f["unidades"] for f in r.filas)
    tot_v = sum(f["facturacion"] for f in r.filas)
    assert abs(tot_u - 75_235) < 1
    assert abs(tot_v - 2_981_285_982.93) < 1


def test_emitidos_contra_muestra_y_no_filas_resumen():
    from pmc.ingest.lectores import emitidos
    r = emitidos.leer(_require("Emitidos vs Entregado PMC.xls"), CORTE)
    assert r.tipo == "emitidos"
    assert r.filas
    # Las filas "Total Orden N" no aparecen como data: ningún SKU empieza con "Total"
    assert not any(f["sku"].lower().startswith("total") for f in r.filas)
    # Fechas son date(), no string
    assert all(isinstance(f["fecha_emision"], dt.date) for f in r.filas)
    # fecha_verificacion solo cuando cant_verificada > 0
    for f in r.filas:
        if f["fecha_verificacion"] is not None:
            assert f["cant_verificada"] > 0


def test_forecast_contra_muestra_suma_modos():
    from pmc.ingest.lectores import forecast
    r = forecast.leer(_require("Facturacion_y_unidades_2027_por_local_y_rubro.xlsx"), CORTE)
    assert r.tipo == "forecast"
    assert r.resumen["anio"] == 2027
    # 7 locales × 11 rubros × 12 meses = 924 posibles. Vienen ~842 (filtrado 0s).
    assert len(r.filas) > 500
    # Cada clave (aaaamm, local, rubro) aparece una sola vez (COMPRA + CONSIGNA sumados).
    claves = {(f["aaaamm"], f["local_txt"], f["rubro_txt"]) for f in r.filas}
    assert len(claves) == len(r.filas)


def test_fmg_contra_muestra_separa_sku_y_familia():
    from pmc.ingest.lectores import fmg
    r = fmg.leer(_require("FMG.xlsx"), CORTE)
    assert r.tipo == "fmg"
    skus = [f for f in r.filas if "sku" in f]
    familias = [f for f in r.filas if "familia" in f]
    assert skus and familias
    assert r.resumen["filas_sku"] == len(skus)
    assert r.resumen["filas_familia"] == len(familias)
    # SKU no tiene `.0` colgando
    assert all(not f["sku"].endswith(".0") for f in skus)


def test_kpi_lead_time_contra_muestra_explode_oc():
    from pmc.ingest.lectores import kpi_lead_time
    r = kpi_lead_time.leer(_require("KPI Lead Time Ingresos DISA 2026.xlsx"), CORTE)
    assert r.tipo == "kpi_lead_time"
    assert r.filas
    # OC no tiene `.0`
    assert all(not f["oc"].endswith(".0") for f in r.filas)
    # 12 meses (sin GRAFICOS)
    assert len(r.resumen["hojas"]) == 12


def test_kpi_buffer_contra_muestra():
    from pmc.ingest.lectores import kpi_buffer
    r = kpi_buffer.leer(_require("KPI Volumen Buffer 2026.xlsx"), CORTE)
    assert r.tipo == "kpi_buffer"
    assert r.filas
    assert r.resumen["aep"] + r.resumen["disa"] == r.resumen["filas_leidas"]
    assert all(f["entregado"] in ("AEP", "DISA") for f in r.filas)


def test_stubs_devuelven_vacio_con_warning(tmp_path: Path):
    from pmc.ingest.lectores import niveles_fmg, plazos_pago
    for mod in (niveles_fmg, plazos_pago):
        r = mod.leer(tmp_path / "x.xlsx", CORTE)
        assert r.filas == []
        assert r.warnings
        assert "pendiente" in r.warnings[0].lower() or "muestra" in r.warnings[0].lower()


# ---------------------------------------------------------------------------
# Helpers de parseo
# ---------------------------------------------------------------------------


def test_parsear_fecha_es():
    from pmc.ingest.lectores import parsear_fecha_es
    assert parsear_fecha_es("02-OCT-2026") == dt.date(2026, 10, 2)
    assert parsear_fecha_es("31-DIC-2026") == dt.date(2026, 12, 31)
    assert parsear_fecha_es("") is None
    assert parsear_fecha_es(None) is None
    assert parsear_fecha_es("02-FEB-2026") == dt.date(2026, 2, 2)


def test_num_coma_decimal():
    from pmc.ingest.lectores import num_coma_decimal
    assert num_coma_decimal("165,00") == 165.0
    assert num_coma_decimal("0") == 0.0
    assert num_coma_decimal(5.5) == 5.5
    assert num_coma_decimal("") is None
    assert num_coma_decimal(None) is None


def test_sku_normaliza_punto_cero():
    from pmc.ingest.lectores import _sku
    assert _sku("665026.0") == "665026"
    assert _sku("665026") == "665026"
    assert _sku(665026) == "665026"
    assert _sku("ABC-123") == "ABC-123"
    assert _sku("") == ""
