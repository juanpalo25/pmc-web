"""Migración inicial: desde `Modelo_PMC.xlsx` + `Historico_PMC.csv` a la base SQLite.

Qué se migra (hojas del kit → tablas):
    Configuracion          → param (nivel=total)
    Rubros                 → param (nivel=rubro) × claves [meses_cobertura, emisiones_base, max_emisiones, top10_emision_extra]
    Cobertura              → cobertura_rubro_prov
    Proveedores            → proveedor + param_proveedor_cond (plazo, verificacion, pago)
    Productos              → proveedor, marca, producto
    Pendientes             → oc_linea (origen='migracion_pendientes') — semilla de OC antigua
    Forecast               → forecast_version + forecast (versión inicial)
    Lanzamientos           → lanzamientos
    Acciones               → acciones
    PagoEspecial           → pago_especial
    MarcasSinReposicion    → marcas_sin_reposicion
    Esenciales             → esenciales
    FMG                    → fmg (versión 0, mínimo si viene cargado)
    Presupuesto            → presupuesto
    Historico_PMC.csv      → venta_mensual

Qué NO se migra (viene de los exportes semanales en Fase 2):
    Stock, OCEmitidas, VentasMes.

Es idempotente: cada tipo borra y reinserta. Registra todo en una fila de `carga`
con tipo='migracion_inicial'.

Uso:
    python -m migracion.importar_modelo_actual \
        --modelo referencia/kit/Modelo_PMC.xlsx \
        --historico referencia/kit/Historico_PMC.csv
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Iterable

import openpyxl

from pmc import db

# Ancho de cada hoja (cantidad de columnas útiles desde la col B, 1-based en openpyxl → 2..width+1).
# Coincide con el POC (`referencia/poc/poc_build_input.py`).
HOJAS: dict[str, int] = {
    "Configuracion": 2,
    "Rubros": 5,
    "Proveedores": 5,
    "Cobertura": 3,
    "Productos": 9,
    "Stock": 3,
    "FMG": 5,
    "Pendientes": 13,
    "Forecast": 13,
    "Lanzamientos": 10,
    "Acciones": 9,
    "PagoEspecial": 5,
    "VentasMes": 5,
    "Presupuesto": 7,
    "OCEmitidas": 11,
    "MarcasSinReposicion": 4,
    "Esenciales": 5,
}

EXCEL_EPOCH = dt.datetime(1899, 12, 30)

# ---------------------------------------------------------------------------
# Lectura de Excel (idéntica al POC: openpyxl desde la fila 7, col B)
# ---------------------------------------------------------------------------


def _val(x: Any) -> Any:
    """Convierte datetime/date a serial Excel (como lo hace Actualizar_PMC.ps1)."""
    if isinstance(x, dt.datetime):
        return (x - EXCEL_EPOCH).days + (x - EXCEL_EPOCH).seconds / 86400
    if isinstance(x, dt.date):
        return (dt.datetime(x.year, x.month, x.day) - EXCEL_EPOCH).days
    return x


def leer_modelo(path: Path) -> dict[str, list[list[Any]]]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out: dict[str, list[list[Any]]] = {}
    for hoja, width in HOJAS.items():
        rows: list[list[Any]] = []
        for r in wb[hoja].iter_rows(min_row=7, min_col=2, max_col=width + 1, values_only=True):
            if r[0] is None or r[0] == "":
                continue
            rows.append([_val(x) for x in r])
        out[hoja] = rows
    wb.close()
    return out


def leer_historico(path: Path) -> list[tuple[int, str, str, float, float]]:
    """Devuelve filas [mes_serial, local, sku, unidades, facturacion]."""
    out: list[tuple[int, str, str, float, float]] = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            try:
                mes = int(float(r["Mes"]))
            except (TypeError, ValueError):
                continue
            out.append(
                (
                    mes,
                    (r.get("Local") or "").strip(),
                    (r.get("SKU") or "").strip(),
                    float(r.get("Unidades") or 0),
                    float(r.get("Facturacion") or 0),
                )
            )
    return out


# ---------------------------------------------------------------------------
# Helpers de normalización
# ---------------------------------------------------------------------------


def _s(x: Any) -> str:
    if x is None:
        return ""
    return str(x).strip()


def _n(x: Any) -> float | None:
    s = _s(x)
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _i(x: Any) -> int | None:
    v = _n(x)
    return int(v) if v is not None else None


def _si(x: Any) -> int:
    return 1 if _s(x).upper().replace("Í", "I") == "SI" else 0


def _hash_archivo(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _serial_excel_a_aaaamm(serial: int | float | None) -> int | None:
    if serial is None:
        return None
    try:
        d = EXCEL_EPOCH + dt.timedelta(days=int(serial))
    except (OverflowError, ValueError):
        return None
    return d.year * 100 + d.month


# ---------------------------------------------------------------------------
# Resolvedores de catálogo
# ---------------------------------------------------------------------------


class Resolver:
    """Resuelve rubros/proveedores/marcas/locales contra la base. Upsert de proveedor/marca."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self._rubros = {r["texto_externo"]: r["rubro_codigo"] for r in conn.execute(
            "SELECT texto_externo, rubro_codigo FROM map_rubro WHERE fuente = 'kit';"
        )}
        self._locales = {r["texto_externo"]: r["local_codigo"] for r in conn.execute(
            "SELECT texto_externo, local_codigo FROM map_local WHERE fuente = 'kit';"
        )}
        self._prov_cache: set[str] = {
            r["codigo"] for r in conn.execute("SELECT codigo FROM proveedor;")
        }
        self._marca_cache: set[str] = {
            r["codigo"] for r in conn.execute("SELECT codigo FROM marca;")
        }

    def rubro(self, texto: str) -> str | None:
        t = _s(texto)
        return self._rubros.get(t)

    def local(self, texto: str) -> str | None:
        return self._locales.get(_s(texto))

    def proveedor(self, nombre: str) -> str:
        """Upsert por nombre."""
        n = _s(nombre)
        if not n:
            return ""
        if n not in self._prov_cache:
            self.conn.execute(
                "INSERT OR IGNORE INTO proveedor (codigo, nombre) VALUES (?, ?);",
                (n, n),
            )
            self._prov_cache.add(n)
        return n

    def marca(self, nombre: str, proveedor_codigo: str | None = None) -> str:
        n = _s(nombre)
        if not n:
            return ""
        if n not in self._marca_cache:
            self.conn.execute(
                "INSERT OR IGNORE INTO marca (codigo, nombre, proveedor_codigo) VALUES (?, ?, ?);",
                (n, n, proveedor_codigo or None),
            )
            self._marca_cache.add(n)
        return n


# ---------------------------------------------------------------------------
# Importadores por hoja
# ---------------------------------------------------------------------------


def _clear(conn: sqlite3.Connection, tablas: Iterable[str]) -> None:
    for t in tablas:
        conn.execute(f"DELETE FROM {t};")


def importar_configuracion(conn: sqlite3.Connection, rows: list[list[Any]]) -> int:
    """Configuracion (clave/valor) → param nivel=total.

    IMPORTANTE: la `clave` queda con el texto literal del kit ('Mes PMC', 'Dias AEP',
    'Deposito 1', ...). El motor las lee así desde el JSON, por paridad.
    """
    conn.execute("DELETE FROM param WHERE nivel = 'total';")
    n = 0
    for r in rows:
        clave = _s(r[0])
        if not clave:
            continue
        valor = r[1] if len(r) > 1 else None
        conn.execute(
            """
            INSERT INTO param (clave, nivel, nivel_valor, valor)
            VALUES (?, 'total', '', ?)
            ON CONFLICT(clave, nivel, nivel_valor) DO UPDATE SET valor = excluded.valor, updated_at = datetime('now');
            """,
            (clave, json.dumps(valor, default=str)),
        )
        n += 1
    return n


def importar_rubros(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    """Rubros: nombre, meses, base, max, top10. Un param por clave × rubro.

    Guarda el nombre tal cual del kit ('Cosmética', 'Juguetería', ...) en `rubro.nombre`,
    porque es el texto que el motor consume en Rubros/Productos/Forecast.
    """
    conn.execute("DELETE FROM param WHERE nivel = 'rubro';")
    n = 0
    for r in rows:
        nombre_kit = _s(r[0])
        rubro = resolver.rubro(nombre_kit)
        if not rubro:
            print(f"  [rubros] sin mapeo: {nombre_kit!r} - se omite", file=sys.stderr)
            continue
        conn.execute("UPDATE rubro SET nombre = ? WHERE codigo = ?;", (nombre_kit, rubro))
        meses = _n(r[1])
        base = _i(r[2])
        maximo = _i(r[3])
        top10 = _si(r[4]) if len(r) > 4 else 0
        for clave, valor in [
            ("meses_cobertura", meses),
            ("emisiones_base", base),
            ("max_emisiones", maximo),
            ("top10_emision_extra", top10),
        ]:
            if valor is None:
                continue
            conn.execute(
                """
                INSERT INTO param (clave, nivel, nivel_valor, valor) VALUES (?, 'rubro', ?, ?)
                ON CONFLICT(clave, nivel, nivel_valor) DO UPDATE SET valor = excluded.valor, updated_at = datetime('now');
                """,
                (clave, rubro, json.dumps(valor)),
            )
        n += 1
    return n


def importar_proveedores(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM param_proveedor_cond;")
    n = 0
    for r in rows:
        nombre = _s(r[0])
        if not nombre:
            continue
        cod = resolver.proveedor(nombre)
        conn.execute(
            """
            INSERT INTO param_proveedor_cond (
                proveedor_codigo, plazo_dias, verificacion_dias, pago_terms, pago_metodo, override_app
            ) VALUES (?, ?, ?, ?, ?, 1);
            """,
            (cod, _n(r[1]), _n(r[2]), _s(r[3]) or None, _s(r[4]) or None),
        )
        n += 1
    return n


def importar_cobertura(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM cobertura_rubro_prov;")
    n = 0
    for r in rows:
        rubro = resolver.rubro(r[0])
        prov = resolver.proveedor(r[1])
        meses = _n(r[2])
        if not rubro or not prov or meses is None:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO cobertura_rubro_prov (rubro_codigo, proveedor_codigo, meses) VALUES (?, ?, ?);",
            (rubro, prov, meses),
        )
        n += 1
    return n


def importar_productos(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM producto;")
    n = 0
    sin_rubro = 0
    for r in rows:
        sku = _s(r[0])
        if not sku:
            continue
        rubro = resolver.rubro(r[1])
        if not rubro:
            sin_rubro += 1
            continue
        prov = resolver.proveedor(r[2])
        marca = resolver.marca(r[3], prov)
        modalidad_kit = _s(r[4])  # texto literal del Excel (preserva tildes/mayúsculas)
        modalidad_txt = modalidad_kit.upper()
        activo = _si(r[5])
        costo = _n(r[6])
        if costo is None:
            modalidad = "Sin clasificar"
        elif costo == 0:
            modalidad = "Consignacion"
        elif modalidad_txt == "COMPRA":
            modalidad = "Compra"
        else:
            modalidad = "Compra"
        fecha_alta = _i(r[7])
        peso_sku_nuevo = _n(r[8])
        conn.execute(
            """
            INSERT INTO producto (
                sku, rubro_codigo, proveedor_codigo, marca_codigo,
                modalidad, modalidad_kit, activo, costo, fecha_alta, peso_sku_nuevo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (sku, rubro, prov, marca, modalidad, modalidad_kit, activo, costo, fecha_alta, peso_sku_nuevo),
        )
        n += 1
    if sin_rubro:
        print(f"  [productos] {sin_rubro} SKU omitidos por rubro no mapeado", file=sys.stderr)
    return n


def importar_pendientes(
    conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver, carga_id: int
) -> int:
    """Pendientes = semilla de OC (origen='migracion_pendientes')."""
    conn.execute("DELETE FROM oc_linea WHERE origen = 'migracion_pendientes';")
    n = 0
    for r in rows:
        oc = _s(r[0])
        sku = _s(r[1])
        destino = resolver.local(r[3])
        if not oc or not sku or not destino:
            continue
        prod = conn.execute("SELECT proveedor_codigo, rubro_codigo FROM producto WHERE sku = ?;", (sku,)).fetchone()
        prov = prod["proveedor_codigo"] if prod else None
        rubro = prod["rubro_codigo"] if prod else None
        ordered = _n(r[4]) or 0
        verified = _n(r[7]) or 0
        physical = _n(r[9]) or 0
        pendiente = max(0.0, ordered - max(verified, physical))
        cerrada = _si(r[11]) if len(r) > 11 else 0
        confirmar = _si(r[12]) if len(r) > 12 else 0
        estado = "cerrada" if cerrada else "abierta"
        conn.execute(
            """
            INSERT INTO oc_linea (
                oc, sku, destino, fecha_oc, fecha_verificacion, fecha_dep, fecha_reestimada,
                cantidad_pedida, cantidad_verificada, pendiente, costo,
                rubro_codigo, proveedor_codigo, confirmar, estado, origen, ultima_carga_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'migracion_pendientes', ?)
            ON CONFLICT(oc, sku, destino) DO UPDATE SET
                fecha_oc = excluded.fecha_oc,
                fecha_verificacion = excluded.fecha_verificacion,
                fecha_dep = excluded.fecha_dep,
                fecha_reestimada = excluded.fecha_reestimada,
                cantidad_pedida = excluded.cantidad_pedida,
                cantidad_verificada = excluded.cantidad_verificada,
                pendiente = excluded.pendiente,
                costo = excluded.costo,
                confirmar = excluded.confirmar,
                estado = excluded.estado,
                origen = 'migracion_pendientes',
                ultima_carga_id = excluded.ultima_carga_id;
            """,
            (
                oc, sku, destino,
                _i(r[2]),     # fecha emision (r[2])
                _i(r[8]),     # fecha verificacion (r[8] = vd)
                _i(r[6]),     # fecha dep (r[6])
                _i(r[10]),    # eta reestimada (r[10])
                ordered, verified, pendiente, None,
                rubro, prov, confirmar, estado, carga_id,
            ),
        )
        n += 1
    return n


def importar_forecast(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver, carga_id: int) -> int:
    """Forecast del Modelo_PMC.xlsx como versión 1 (migración)."""
    conn.execute("DELETE FROM forecast;")
    conn.execute("DELETE FROM forecast_version;")
    cur = conn.execute(
        "INSERT INTO forecast_version (descripcion, carga_id, activa) VALUES (?, ?, 1);",
        ("Migración inicial — forecast del Modelo_PMC.xlsx", carga_id),
    )
    version = cur.lastrowid
    n = 0
    for r in rows:
        mes = _serial_excel_a_aaaamm(_i(r[0]))
        local = resolver.local(r[1])
        rubro = resolver.rubro(r[2])
        if not mes or not local or not rubro:
            continue
        unidades = _n(r[3]) or 0
        importe = _n(r[4]) or 0
        conn.execute(
            """
            INSERT OR REPLACE INTO forecast (
                version, mes, local_codigo, rubro_codigo, unidades, importe,
                override_unidades, override_importe, share_unidades, share_importe,
                apertura_u_compra, apertura_u_consigna, apertura_v_compra, apertura_v_consigna
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                version, mes, local, rubro, unidades, importe,
                _n(r[5]) if len(r) > 5 else None,
                _n(r[6]) if len(r) > 6 else None,
                _n(r[7]) if len(r) > 7 else None,
                _n(r[8]) if len(r) > 8 else None,
                _n(r[9]) if len(r) > 9 else None,
                _n(r[10]) if len(r) > 10 else None,
                _n(r[11]) if len(r) > 11 else None,
                _n(r[12]) if len(r) > 12 else None,
            ),
        )
        n += 1
    return n


def importar_lanzamientos(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM lanzamientos;")
    n = 0
    for r in rows:
        if not _s(r[1]):
            continue
        marca = resolver.marca(r[1], resolver.proveedor(r[2]))
        local = resolver.local(r[3])
        conn.execute(
            """
            INSERT INTO lanzamientos (
                marca_codigo, local_codigo, desde, hasta, unidades, share_pct, nota
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                marca, local, _i(r[4]), _i(r[4]),
                _n(r[5]), _n(r[7]),
                json.dumps({"rubro": _s(r[0]), "valor_fijo": _n(r[6]), "share_valor": _n(r[8]), "modalidad": _s(r[9])}),
            ),
        )
        n += 1
    return n


def importar_acciones(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM acciones;")
    n = 0
    for r in rows:
        if not _s(r[1]):
            continue
        marca = resolver.marca(r[1], resolver.proveedor(r[2]))
        local = resolver.local(r[3])
        conn.execute(
            """
            INSERT INTO acciones (
                marca_codigo, local_codigo, desde, hasta, ajuste_pct, nota
            ) VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                marca, local, _i(r[4]), _i(r[5]),
                _n(r[6]),
                json.dumps({"rubro": _s(r[0]), "ajuste_valor": _n(r[7])}),
            ),
        )
        n += 1
    return n


def importar_pago_especial(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM pago_especial;")
    n = 0
    for r in rows:
        prov = resolver.proveedor(r[0])
        if not prov:
            continue
        marca = resolver.marca(r[1], prov) if _s(r[1]) else None
        conn.execute(
            """
            INSERT INTO pago_especial (
                proveedor_codigo, marca_codigo, fecha_desde, fecha_hasta, terms, metodo
            ) VALUES (?, ?, ?, ?, ?, ?);
            """,
            (prov, marca, _i(r[2]), _i(r[2]), _s(r[3]) or None, _s(r[4]) or None),
        )
        n += 1
    return n


def importar_marcas_sin_reposicion(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM marcas_sin_reposicion;")
    n = 0
    for r in rows:
        nombre = _s(r[0])
        if not nombre:
            continue
        prov = resolver.proveedor(r[1]) if _s(r[1]) else None
        marca = resolver.marca(nombre, prov)
        activa = _si(r[2])
        conn.execute(
            "INSERT OR REPLACE INTO marcas_sin_reposicion (marca_codigo, activa) VALUES (?, ?);",
            (marca, activa),
        )
        n += 1
    return n


def importar_fmg(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver, carga_id: int) -> int:
    """FMG del kit → fmg versión 0. Mínimo opcional (se edita en la app si falta)."""
    conn.execute("DELETE FROM fmg WHERE version = 0;")
    n = 0
    for r in rows:
        sku = _s(r[0])
        local = resolver.local(r[1])
        if not sku or not local:
            continue
        minimo = _n(r[2])
        conn.execute(
            """
            INSERT OR REPLACE INTO fmg (version, local_codigo, sku, es_generico, descripcion_generica, minimo, carga_id)
            VALUES (0, ?, ?, 0, NULL, ?, ?);
            """,
            (local, sku, minimo, carga_id),
        )
        n += 1
    return n


def importar_esenciales(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM esenciales;")
    n = 0
    for r in rows:
        sku = _s(r[0])
        local = resolver.local(r[1])
        minimo = _n(r[2])
        if not sku or not local or minimo is None:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO esenciales (sku, local_codigo, minimo, desde, hasta)
            VALUES (?, ?, ?, ?, ?);
            """,
            (sku, local, minimo, _i(r[3]), _i(r[4])),
        )
        n += 1
    return n


def importar_presupuesto(conn: sqlite3.Connection, rows: list[list[Any]], resolver: Resolver) -> int:
    conn.execute("DELETE FROM presupuesto;")
    n = 0
    for r in rows:
        mes = _serial_excel_a_aaaamm(_i(r[0]))
        rubro = resolver.rubro(r[1])
        monto = _n(r[2])
        estado = _s(r[4]) if len(r) > 4 else ""
        if not mes or not rubro or monto is None:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO presupuesto (mes, rubro_codigo, monto, estado) VALUES (?, ?, ?, ?);",
            (mes, rubro, monto, estado),
        )
        n += 1
    return n


def importar_historico(
    conn: sqlite3.Connection, filas: list[tuple[int, str, str, float, float]], carga_id: int
) -> int:
    """Historico_PMC.csv → venta_mensual. Serial Excel del mes → AAAAMM."""
    conn.execute("DELETE FROM venta_mensual;")
    locales = {r["texto_externo"]: r["local_codigo"] for r in conn.execute(
        "SELECT texto_externo, local_codigo FROM map_local WHERE fuente = 'kit';"
    )}
    n = 0
    sin_local = 0
    for mes_serial, local_txt, sku, unidades, facturacion in filas:
        local = locales.get(local_txt)
        if not local or not sku:
            sin_local += 1
            continue
        aaaamm = _serial_excel_a_aaaamm(mes_serial)
        if not aaaamm:
            continue
        conn.execute(
            """
            INSERT INTO venta_mensual (aaaamm, local_codigo, sku, unidades, facturacion, es_mes_parcial, carga_id)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            ON CONFLICT(aaaamm, local_codigo, sku) DO UPDATE SET
                unidades = unidades + excluded.unidades,
                facturacion = facturacion + excluded.facturacion,
                carga_id = excluded.carga_id;
            """,
            (aaaamm, local, sku, unidades, facturacion, carga_id),
        )
        n += 1
    if sin_local:
        print(f"  [historico] {sin_local} filas omitidas por local sin mapeo", file=sys.stderr)
    return n


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------


def correr(modelo_path: Path, historico_path: Path) -> dict[str, int]:
    db.migrar()
    conn = db.connect()
    try:
        print(f"-> Leyendo Modelo_PMC.xlsx ({modelo_path})")
        hojas = leer_modelo(modelo_path)
        print(f"-> Leyendo Historico_PMC.csv ({historico_path})")
        historico = leer_historico(historico_path)

        hash_modelo = _hash_archivo(modelo_path)

        with db.transaction(conn):
            # Carga única que agrupa toda la migración.
            cur = conn.execute(
                """
                INSERT INTO carga (
                    tipo, archivo, hash_sha256, fecha_corte, estado, mensaje
                ) VALUES ('migracion_inicial', ?, ?, NULL, 'ok', 'Migración inicial desde el kit')
                ON CONFLICT(hash_sha256, tipo) DO UPDATE SET ts_ejecucion = datetime('now')
                RETURNING id;
                """,
                (str(modelo_path), hash_modelo),
            )
            carga_id = cur.fetchone()["id"]

            resolver = Resolver(conn)

            resumen: dict[str, int] = {}
            resumen["Configuracion"] = importar_configuracion(conn, hojas["Configuracion"])
            resumen["Rubros"] = importar_rubros(conn, hojas["Rubros"], resolver)
            resumen["Proveedores"] = importar_proveedores(conn, hojas["Proveedores"], resolver)
            resumen["Cobertura"] = importar_cobertura(conn, hojas["Cobertura"], resolver)
            resumen["Productos"] = importar_productos(conn, hojas["Productos"], resolver)
            resumen["Pendientes"] = importar_pendientes(conn, hojas["Pendientes"], resolver, carga_id)
            resumen["Forecast"] = importar_forecast(conn, hojas["Forecast"], resolver, carga_id)
            resumen["Lanzamientos"] = importar_lanzamientos(conn, hojas["Lanzamientos"], resolver)
            resumen["Acciones"] = importar_acciones(conn, hojas["Acciones"], resolver)
            resumen["PagoEspecial"] = importar_pago_especial(conn, hojas["PagoEspecial"], resolver)
            resumen["MarcasSinReposicion"] = importar_marcas_sin_reposicion(conn, hojas["MarcasSinReposicion"], resolver)
            resumen["FMG"] = importar_fmg(conn, hojas["FMG"], resolver, carga_id)
            resumen["Esenciales"] = importar_esenciales(conn, hojas["Esenciales"], resolver)
            resumen["Presupuesto"] = importar_presupuesto(conn, hojas["Presupuesto"], resolver)
            resumen["Historial"] = importar_historico(conn, historico, carga_id)

            total = sum(resumen.values())
            conn.execute(
                "UPDATE carga SET filas_ok = ? WHERE id = ?;",
                (total, carga_id),
            )

        return resumen
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="Migración inicial desde el kit del jefe.")
    ap.add_argument("--modelo", type=Path, required=True)
    ap.add_argument("--historico", type=Path, required=True)
    args = ap.parse_args()

    if not args.modelo.exists():
        print(f"No existe el modelo: {args.modelo}", file=sys.stderr)
        return 2
    if not args.historico.exists():
        print(f"No existe el histórico: {args.historico}", file=sys.stderr)
        return 2

    resumen = correr(args.modelo, args.historico)
    print("\nResumen (filas insertadas):")
    for k, v in resumen.items():
        print(f"  {k:24s} {v:>8d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
