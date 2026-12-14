"""Tests del detector de archivos (`pmc.ingest.detectar`).

Cubre:
- Los 11 prefijos de `docs/GUIA_NOMBRES_ARCHIVOS.md` matchean y devuelven el tipo canónico.
- Sufijo opcional ` vN` (v2, v10, ...).
- Nombres mal formados → rechazo con motivo claro.
- Dedupe por (tipo, fecha): gana la mayor versión.
- Dedupe por hash+tipo contra `carga` de la PC.
- Prefijo ignorado (`Ventas Detalle ShopGallery - PMC`) no rompe.
"""
from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

import pytest

from pmc import db
from pmc.ingest import detectar as det


# ---------------------------------------------------------------------------
# parse_nombre: tests unitarios puros (sin filesystem ni base)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("nombre,tipo_esperado,fecha_esperada,version_esperada", [
    ("Stock PMC 2026-12-14.xls",
     "stock_pmc", dt.date(2026, 12, 14), 1),
    ("Bod - Stock por estado de deposito PMC 2026-12-14.xls",
     "stock_bod", dt.date(2026, 12, 14), 1),
    ("Emitidos vs Entregado PMC 2026-12-09.xls",
     "emitidos", dt.date(2026, 12, 9), 1),
    ("Ventas PMC 2026-12-14.xlsx",
     "ventas", dt.date(2026, 12, 14), 1),
    ("Facturacion_y_unidades por local y rubro 2026-12-14.xlsx",
     "forecast", dt.date(2026, 12, 14), 1),
    ("FMG 2026-12-14.xlsx",
     "fmg", dt.date(2026, 12, 14), 1),
    ("Niveles FMG 2026-12-14.xlsx",
     "niveles_fmg", dt.date(2026, 12, 14), 1),
    ("KPI Lead Time Ingresos DISA 2026-12-14.xlsx",
     "kpi_lead_time", dt.date(2026, 12, 14), 1),
    ("KPI Volumen Buffer 2026-12-14.xlsx",
     "kpi_buffer", dt.date(2026, 12, 14), 1),
    ("Presupuesto PMC 2026-12-14.xlsx",
     "presupuesto", dt.date(2026, 12, 14), 1),
    ("Plazos de Pago Proveedores 2026-12-14.xlsx",
     "plazos_pago", dt.date(2026, 12, 14), 1),
])
def test_parse_nombre_todos_los_prefijos(nombre, tipo_esperado, fecha_esperada, version_esperada):
    tipo, fecha, version, ext, motivo = det.parse_nombre(nombre)
    assert motivo is None, f"Motivo inesperado: {motivo}"
    assert tipo == tipo_esperado
    assert fecha == fecha_esperada
    assert version == version_esperada
    assert ext in ("xls", "xlsx")


@pytest.mark.parametrize("nombre,version", [
    ("Stock PMC 2026-12-14 v2.xls", 2),
    ("Stock PMC 2026-12-14 v10.xls", 10),
    ("FMG 2026-12-14 v3.xlsx", 3),
])
def test_parse_nombre_con_sufijo_version(nombre, version):
    tipo, fecha, v, _, motivo = det.parse_nombre(nombre)
    assert motivo is None
    assert tipo is not None
    assert v == version


@pytest.mark.parametrize("nombre", [
    "StockPMC 2026-12-14.xls",            # sin espacio después del prefijo
    "Stock PMC 14-12-2026.xls",           # fecha en formato europeo
    "Stock PMC_2026-12-14.xls",           # underscore en vez de espacio
    "Stock PMC.xls",                      # sin fecha
    "Stock PMC 2026-12-14",               # sin extensión
    "Stock PMC 2026-12-14.csv",           # extensión inválida
    "Stock PMC 2026-12-14 version 2.xls", # sufijo mal escrito
])
def test_parse_nombre_rechaza_mal_formados(nombre):
    tipo, fecha, _, _, motivo = det.parse_nombre(nombre)
    assert motivo is not None
    assert tipo is None


def test_parse_nombre_rechaza_prefijo_desconocido():
    _, _, _, _, motivo = det.parse_nombre("Cualquier Cosa 2026-12-14.xlsx")
    assert motivo is not None
    assert "Prefijo desconocido" in motivo


def test_parse_nombre_rechaza_fecha_imposible():
    _, _, _, _, motivo = det.parse_nombre("Stock PMC 2026-13-14.xls")
    assert motivo is not None
    assert "Fecha inválida" in motivo


def test_parse_nombre_ignora_ventas_detalle():
    tipo, fecha, _, _, motivo = det.parse_nombre("Ventas Detalle ShopGallery - PMC 2026-12-14.xls")
    # Se marca como ignorado explícito, no como rechazo.
    assert tipo is None
    assert motivo is not None and "ignorado" in motivo.lower()


# ---------------------------------------------------------------------------
# detectar(): tests con filesystem (tmp_path) y DB temporal
# ---------------------------------------------------------------------------


def _hacer_archivo(dir_: Path, nombre: str, contenido: bytes = b"") -> Path:
    # Para que el hash sea distinto si el nombre es distinto, mezclamos el nombre en el contenido.
    path = dir_ / nombre
    path.write_bytes(contenido or (b"dummy-" + nombre.encode("utf-8")))
    return path


@pytest.fixture
def db_vacia(tmp_path: Path) -> Path:
    path = tmp_path / "pmc.sqlite"
    db.migrar(path)
    return path


def test_detectar_archivos_validos(tmp_path: Path, db_vacia: Path):
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    _hacer_archivo(entrada, "Stock PMC 2026-12-14.xls")
    _hacer_archivo(entrada, "Ventas PMC 2026-12-14.xlsx")
    _hacer_archivo(entrada, "Emitidos vs Entregado PMC 2026-12-14.xls")

    res = det.detectar(entrada, db_vacia)
    tipos = sorted(t.tipo for t in res.tareas)
    assert tipos == ["emitidos", "stock_pmc", "ventas"]
    assert res.rechazos == []
    # Orden: stock_pmc va antes que ventas, que va antes que emitidos.
    assert [t.tipo for t in res.tareas] == ["stock_pmc", "ventas", "emitidos"]


def test_detectar_rechaza_nombres_malos(tmp_path: Path, db_vacia: Path):
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    # - Mal formato (sin separación espacio/fecha): no matchea el regex.
    _hacer_archivo(entrada, "Algo_sin_fecha.xls")
    # - Matchea regex pero prefijo desconocido.
    _hacer_archivo(entrada, "StockPMC 2026-12-14.xls")
    # - Fecha imposible (mes 13).
    _hacer_archivo(entrada, "Stock PMC 2026-13-14.xls")

    res = det.detectar(entrada, db_vacia)
    assert len(res.tareas) == 0
    motivos = [r.motivo for r in res.rechazos]
    assert any("Nombre no cumple" in m for m in motivos)
    assert any("Prefijo desconocido" in m for m in motivos)
    assert any("Fecha inválida" in m for m in motivos)


def test_detectar_ignora_ventas_detalle(tmp_path: Path, db_vacia: Path):
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    _hacer_archivo(entrada, "Ventas Detalle ShopGallery - PMC 2026-12-14.xls")
    _hacer_archivo(entrada, "Ventas PMC 2026-12-14.xlsx")

    res = det.detectar(entrada, db_vacia)
    assert [t.tipo for t in res.tareas] == ["ventas"]
    assert len(res.ignorados) == 1
    assert res.rechazos == []


def test_detectar_gana_version_mas_alta(tmp_path: Path, db_vacia: Path):
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    # Mismo tipo, misma fecha, dos versiones. Contenidos distintos para hashes distintos.
    _hacer_archivo(entrada, "Stock PMC 2026-12-14.xls", b"v1")
    _hacer_archivo(entrada, "Stock PMC 2026-12-14 v2.xls", b"v2")
    _hacer_archivo(entrada, "Stock PMC 2026-12-14 v3.xls", b"v3")

    res = det.detectar(entrada, db_vacia)
    assert len(res.tareas) == 1
    assert res.tareas[0].version == 3
    assert res.tareas[0].nombre == "Stock PMC 2026-12-14 v3.xls"
    # Las otras dos quedan en ignorados.
    assert len(res.ignorados) == 2


def test_detectar_dedupe_por_hash(tmp_path: Path, db_vacia: Path):
    """Si el mismo (hash, tipo) ya está en `carga`, el archivo no vuelve a tarea."""
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    archivo = _hacer_archivo(entrada, "Stock PMC 2026-12-14.xls", b"contenido-fijo")
    h = hashlib.sha256(archivo.read_bytes()).hexdigest()

    # Simular una carga anterior.
    conn = db.connect(db_vacia)
    try:
        conn.execute(
            """
            INSERT INTO carga (tipo, archivo, hash_sha256, estado)
            VALUES ('stock_pmc', ?, ?, 'ok');
            """,
            (str(archivo), h),
        )
        conn.commit()
    finally:
        conn.close()

    res = det.detectar(entrada, db_vacia)
    assert res.tareas == []
    assert len(res.ignorados) == 1


def test_detectar_mismo_hash_distinto_tipo_no_deduplica(tmp_path: Path, db_vacia: Path):
    """Un archivo con hash idéntico pero distinto tipo sí es una tarea nueva.
    (Hipotético pero el schema lo permite: `UNIQUE(hash_sha256, tipo)`.)"""
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    archivo = _hacer_archivo(entrada, "Stock PMC 2026-12-14.xls", b"x")
    h = hashlib.sha256(archivo.read_bytes()).hexdigest()

    conn = db.connect(db_vacia)
    try:
        conn.execute(
            "INSERT INTO carga (tipo, archivo, hash_sha256, estado) VALUES ('ventas', ?, ?, 'ok');",
            (str(archivo), h),
        )
        conn.commit()
    finally:
        conn.close()

    res = det.detectar(entrada, db_vacia)
    assert len(res.tareas) == 1
    assert res.tareas[0].tipo == "stock_pmc"


def test_detectar_sin_carpeta(tmp_path: Path, db_vacia: Path):
    """Si `entrada` no existe, devuelve vacío (no explota)."""
    res = det.detectar(tmp_path / "no_existe", db_vacia)
    assert res.tareas == []
    assert res.rechazos == []
    assert res.ignorados == []


def test_hash_sha256_estable(tmp_path: Path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"hola")
    h1 = det.hash_sha256(f)
    h2 = det.hash_sha256(f)
    assert h1 == h2
    assert h1 == hashlib.sha256(b"hola").hexdigest()
