"""Cargadores por tipo de archivo. Aplican las reglas §3.3 de CLAUDE.md.

Interfaz: `cargar(tipo, resultado, conn, carga_id)` dispatches por tipo canónico.
Cada cargador recibe un `LecturaResultado`, los helpers de resolución de mapeos y una
conexión SQLite abierta en una transacción del orquestador.

Reglas destacadas:
- **Emitidos — regla "no informada" (§3.3)**: al recibir un archivo con fecha de corte
  C y H_min = min(fecha_emision) del archivo, cualquier `oc_linea` en estado abierta/cerrada
  con fecha_oc ∈ [H_min, C] que NO vino → `estado = no_informada` + alerta.
- Stock: inserta foto completa (clave fecha_corte × ubicación × SKU × fuente).
- Ventas: upsert por (aaaamm, local, sku). La última carga pisa los meses que trae.
- Forecast: versión nueva completa.
- FMG: versión nueva completa (carga_id = version).
- Presupuesto: upsert por (mes, rubro).
- KPI: upsert por OC.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from typing import Any

from .lectores import LecturaResultado, serial_excel


# ---------------------------------------------------------------------------
# Resolver de mapeos
# ---------------------------------------------------------------------------


class Resolver:
    """Cachea consultas a `local`, `rubro`, `proveedor`, `marca` y sus mapeos."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        # Mapeos por fuente: {(texto_lower, fuente): codigo}
        self._locales: dict[tuple[str, str], str] = {}
        for r in conn.execute("SELECT texto_externo, fuente, local_codigo FROM map_local;"):
            self._locales[(r["texto_externo"].lower(), r["fuente"])] = r["local_codigo"]
        self._rubros: dict[tuple[str, str], str] = {}
        for r in conn.execute("SELECT texto_externo, fuente, rubro_codigo FROM map_rubro;"):
            self._rubros[(r["texto_externo"].lower(), r["fuente"])] = r["rubro_codigo"]
        # Cache de proveedores existentes (upsert)
        self._prov: set[str] = {r["codigo"] for r in conn.execute("SELECT codigo FROM proveedor;")}
        self._marcas: set[str] = {r["codigo"] for r in conn.execute("SELECT codigo FROM marca;")}
        self._productos: set[str] = {r["sku"] for r in conn.execute("SELECT sku FROM producto;")}

    def local(self, texto: str, fuente: str) -> str | None:
        if not texto:
            return None
        key = (texto.lower().strip(), fuente)
        return self._locales.get(key)

    def rubro(self, texto: str, fuente: str) -> str | None:
        if not texto:
            return None
        return self._rubros.get((texto.lower().strip(), fuente))

    def proveedor_upsert(self, nombre: str) -> str:
        n = nombre.strip() if nombre else ""
        if not n:
            return ""
        if n not in self._prov:
            self.conn.execute(
                "INSERT OR IGNORE INTO proveedor (codigo, nombre) VALUES (?, ?);",
                (n, n),
            )
            self._prov.add(n)
        return n

    def marca_upsert(self, nombre: str, proveedor_codigo: str | None = None) -> str:
        n = nombre.strip() if nombre else ""
        if not n:
            return ""
        if n not in self._marcas:
            self.conn.execute(
                "INSERT OR IGNORE INTO marca (codigo, nombre, proveedor_codigo) VALUES (?, ?, ?);",
                (n, n, proveedor_codigo or None),
            )
            self._marcas.add(n)
        return n

    def producto_upsert(self, sku: str, rubro_codigo: str | None, proveedor_codigo: str | None,
                        marca_codigo: str | None, costo: float | None = None,
                        descripcion: str = "") -> str:
        """Si el SKU no existe en el maestro, lo crea con 'Sin clasificar' hasta tener costo."""
        if not sku:
            return ""
        if sku in self._productos:
            return sku
        # Modalidad por costo
        if costo is None:
            modalidad = "Sin clasificar"
        elif costo == 0:
            modalidad = "Consignacion"
        else:
            modalidad = "Compra"
        self.conn.execute(
            """
            INSERT OR IGNORE INTO producto
                (sku, descripcion, rubro_codigo, proveedor_codigo, marca_codigo,
                 modalidad, modalidad_kit, activo, costo)
            VALUES (?, ?, ?, ?, ?, ?, '', 1, ?);
            """,
            (sku, descripcion, rubro_codigo, proveedor_codigo, marca_codigo, modalidad, costo),
        )
        self._productos.add(sku)
        return sku


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


def cargar(tipo: str, resultado: LecturaResultado, conn: sqlite3.Connection,
           carga_id: int) -> dict[str, Any]:
    """Devuelve un dict con contadores para el orquestador."""
    resolver = Resolver(conn)
    fn = _CARGADORES.get(tipo)
    if fn is None:
        return {"error": f"Sin cargador para tipo {tipo!r}"}
    return fn(resultado, conn, carga_id, resolver)


# ---------------------------------------------------------------------------
# STOCK (Bod por estado y Stock PMC) — misma estructura destino: stock_foto
# ---------------------------------------------------------------------------


def _cargar_stock(resultado: LecturaResultado, conn: sqlite3.Connection,
                  carga_id: int, resolver: Resolver, fuente: str) -> dict[str, Any]:
    fecha_corte = serial_excel(resultado.fecha_corte)
    insertadas = 0
    sin_rubro = 0
    for f in resultado.filas:
        rubro = resolver.rubro(f.get("rubro_txt", ""), "kit")
        prov = resolver.proveedor_upsert(f.get("proveedor_txt", ""))
        marca = resolver.marca_upsert(f.get("marca_txt", ""), prov) if f.get("marca_txt") else None
        if not rubro:
            sin_rubro += 1
        resolver.producto_upsert(f["sku"], rubro, prov or None, marca,
                                 costo=f.get("costo"), descripcion=f.get("descripcion", ""))
    conn.executemany(
        """
        INSERT INTO stock_foto (fecha_corte, ubicacion, sku, fuente, cantidad, costo, carga_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(fecha_corte, ubicacion, sku, fuente) DO UPDATE SET
            cantidad = excluded.cantidad,
            costo = excluded.costo,
            carga_id = excluded.carga_id;
        """,
        [(fecha_corte, f["ubicacion"], f["sku"], fuente, f["cantidad"],
          f.get("costo"), carga_id) for f in resultado.filas],
    )
    insertadas = len(resultado.filas)
    return {"insertadas": insertadas, "sin_rubro": sin_rubro}


def cargar_stock_bod(r, c, cid, res):
    return _cargar_stock(r, c, cid, res, fuente="bod_estado")


def cargar_stock_pmc(r, c, cid, res):
    return _cargar_stock(r, c, cid, res, fuente="stock_pmc")


# ---------------------------------------------------------------------------
# VENTAS → venta_mensual (upsert por mes × local × sku)
# ---------------------------------------------------------------------------


def cargar_ventas(resultado: LecturaResultado, conn: sqlite3.Connection,
                  carga_id: int, resolver: Resolver) -> dict[str, Any]:
    sin_local = 0
    rows_a_upsertar = []
    for f in resultado.filas:
        local = resolver.local(f["local_txt"], "ventas")
        if not local:
            sin_local += 1
            continue
        rubro = resolver.rubro(f.get("rubro_txt", ""), "kit")
        prov = resolver.proveedor_upsert(f.get("proveedor_txt", ""))
        marca = resolver.marca_upsert(f.get("marca_txt", ""), prov) if f.get("marca_txt") else None
        resolver.producto_upsert(f["sku"], rubro, prov or None, marca,
                                 descripcion=f.get("descripcion", ""))
        rows_a_upsertar.append((f["aaaamm"], local, f["sku"], f["unidades"],
                                f["facturacion"], f["es_mes_parcial"], carga_id))
    conn.executemany(
        """
        INSERT INTO venta_mensual
            (aaaamm, local_codigo, sku, unidades, facturacion, es_mes_parcial, carga_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(aaaamm, local_codigo, sku) DO UPDATE SET
            unidades = excluded.unidades,
            facturacion = excluded.facturacion,
            es_mes_parcial = excluded.es_mes_parcial,
            carga_id = excluded.carga_id;
        """,
        rows_a_upsertar,
    )
    return {"insertadas": len(rows_a_upsertar), "sin_local": sin_local}


# ---------------------------------------------------------------------------
# EMITIDOS → oc_linea con regla "no informada" (§3.3)
# ---------------------------------------------------------------------------


def cargar_emitidos(resultado: LecturaResultado, conn: sqlite3.Connection,
                    carga_id: int, resolver: Resolver) -> dict[str, Any]:
    if not resultado.filas:
        return {"insertadas": 0, "no_informadas": 0, "sin_destino": 0}

    fecha_corte_serial = serial_excel(resultado.fecha_corte)
    # H_min del archivo (en serial)
    fechas_archivo = [f["fecha_emision"] for f in resultado.filas if f.get("fecha_emision")]
    h_min = min(fechas_archivo)
    h_min_serial = serial_excel(h_min)

    # Claves presentes en el archivo
    claves_archivo: set[tuple[str, str, str]] = set()
    rows_upsert = []
    sin_destino = 0
    for f in resultado.filas:
        destino = resolver.local(f["destino_txt"], "emitidos")
        if not destino:
            sin_destino += 1
            continue
        rubro = resolver.rubro(f.get("rubro_txt", ""), "kit")
        prov = resolver.proveedor_upsert(f.get("proveedor_txt", ""))
        marca = resolver.marca_upsert(f.get("marca_txt", ""), prov) if f.get("marca_txt") else None
        resolver.producto_upsert(f["sku"], rubro, prov or None, marca,
                                 costo=f.get("costo"), descripcion=f.get("descripcion", ""))

        fecha_oc = serial_excel(f["fecha_emision"]) if f.get("fecha_emision") else None
        fecha_verif = serial_excel(f["fecha_verificacion"]) if f.get("fecha_verificacion") else None
        pendiente = f.get("pendiente", 0) or 0
        verificada = f.get("cant_verificada", 0) or 0
        estado = "cerrada" if pendiente <= 0 and verificada > 0 else "abierta"
        claves_archivo.add((f["oc"], f["sku"], destino))
        rows_upsert.append((
            f["oc"], f["sku"], destino,
            fecha_oc, fecha_verif, None,  # fecha_reestimada
            f.get("cant_pedida", 0), verificada, pendiente, f.get("costo"),
            rubro, prov or None, 0, estado, "emitidos", carga_id,
        ))

    # UPSERT de las líneas del archivo
    conn.executemany(
        """
        INSERT INTO oc_linea (
            oc, sku, destino, fecha_oc, fecha_verificacion, fecha_reestimada,
            cantidad_pedida, cantidad_verificada, pendiente, costo,
            rubro_codigo, proveedor_codigo, confirmar, estado, origen, ultima_carga_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(oc, sku, destino) DO UPDATE SET
            fecha_oc = COALESCE(excluded.fecha_oc, fecha_oc),
            fecha_verificacion = COALESCE(excluded.fecha_verificacion, fecha_verificacion),
            cantidad_pedida = excluded.cantidad_pedida,
            cantidad_verificada = excluded.cantidad_verificada,
            pendiente = excluded.pendiente,
            costo = COALESCE(excluded.costo, costo),
            rubro_codigo = COALESCE(excluded.rubro_codigo, rubro_codigo),
            proveedor_codigo = COALESCE(excluded.proveedor_codigo, proveedor_codigo),
            estado = excluded.estado,
            origen = 'emitidos',
            ultima_carga_id = excluded.ultima_carga_id;
        """,
        rows_upsert,
    )

    # Regla "no informada": líneas abiertas/cerradas con fecha_oc ∈ [H_min, C] que no vinieron
    candidatas = conn.execute(
        """
        SELECT oc, sku, destino FROM oc_linea
        WHERE fecha_oc BETWEEN ? AND ?
          AND estado IN ('abierta', 'cerrada')
          AND ultima_carga_id IS NOT ?;
        """,
        (h_min_serial, fecha_corte_serial, carga_id),
    ).fetchall()

    no_informadas = [c for c in candidatas
                     if (c["oc"], c["sku"], c["destino"]) not in claves_archivo]
    if no_informadas:
        conn.executemany(
            """
            UPDATE oc_linea
            SET estado = 'no_informada', ultima_carga_id = ?
            WHERE oc = ? AND sku = ? AND destino = ?;
            """,
            [(carga_id, c["oc"], c["sku"], c["destino"]) for c in no_informadas],
        )
        conn.executemany(
            """
            INSERT INTO oc_linea_hist (oc, sku, destino, campo, valor_viejo, valor_nuevo, carga_id)
            VALUES (?, ?, ?, 'estado', 'abierta_o_cerrada', 'no_informada', ?);
            """,
            [(c["oc"], c["sku"], c["destino"], carga_id) for c in no_informadas],
        )

    return {
        "insertadas": len(rows_upsert),
        "no_informadas": len(no_informadas),
        "sin_destino": sin_destino,
        "h_min": h_min.isoformat(),
    }


# ---------------------------------------------------------------------------
# FORECAST → forecast_version + forecast (versión nueva completa)
# ---------------------------------------------------------------------------


def cargar_forecast(resultado: LecturaResultado, conn: sqlite3.Connection,
                    carga_id: int, resolver: Resolver) -> dict[str, Any]:
    # Desactivamos la versión activa anterior y creamos una nueva activa.
    conn.execute("UPDATE forecast_version SET activa = 0;")
    cur = conn.execute(
        "INSERT INTO forecast_version (descripcion, carga_id, activa) VALUES (?, ?, 1);",
        (f"Forecast cargado el {resultado.fecha_corte}", carga_id),
    )
    version = cur.lastrowid

    rows = []
    sin_local = sin_rubro = 0
    for f in resultado.filas:
        local = resolver.local(f["local_txt"], "forecast")
        rubro = resolver.rubro(f["rubro_txt"], "forecast")
        if not local:
            sin_local += 1
            continue
        if not rubro:
            sin_rubro += 1
            continue
        rows.append((
            version, f["aaaamm"], local, rubro,
            f.get("unidades", 0), f.get("importe", 0),
            None, None, None, None, None, None, None, None,
        ))
    conn.executemany(
        """
        INSERT INTO forecast (
            version, mes, local_codigo, rubro_codigo, unidades, importe,
            override_unidades, override_importe, share_unidades, share_importe,
            apertura_u_compra, apertura_u_consigna, apertura_v_compra, apertura_v_consigna
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    return {"version": version, "insertadas": len(rows),
            "sin_local": sin_local, "sin_rubro": sin_rubro}


# ---------------------------------------------------------------------------
# FMG → fmg + fmg_familia (version = carga_id)
# ---------------------------------------------------------------------------


def cargar_fmg(resultado: LecturaResultado, conn: sqlite3.Connection,
               carga_id: int, resolver: Resolver) -> dict[str, Any]:
    rows_sku = []
    rows_fam = []
    for f in resultado.filas:
        local = f["local_codigo"]
        if "familia" in f:
            rows_fam.append((carga_id, local, f["familia"], None,
                             f.get("descripcion_generica", ""), carga_id))
        else:
            rows_sku.append((carga_id, local, f["sku"], 0, "", None, carga_id))
    if rows_sku:
        conn.executemany(
            """
            INSERT OR REPLACE INTO fmg
                (version, local_codigo, sku, es_generico, descripcion_generica, minimo, carga_id)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            rows_sku,
        )
    if rows_fam:
        conn.executemany(
            """
            INSERT OR REPLACE INTO fmg_familia
                (version, local_codigo, familia, minimo, descripcion_generica, carga_id)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            rows_fam,
        )
    return {"version": carga_id, "skus": len(rows_sku), "familias": len(rows_fam)}


# ---------------------------------------------------------------------------
# KPI Lead Time → lead_time_oc (upsert por OC × proveedor)
# ---------------------------------------------------------------------------


def cargar_kpi_lead_time(resultado: LecturaResultado, conn: sqlite3.Connection,
                         carga_id: int, resolver: Resolver) -> dict[str, Any]:
    rows = []
    for f in resultado.filas:
        prov = resolver.proveedor_upsert(f["proveedor_txt"])
        rubro = resolver.rubro(f.get("rubro_txt", ""), "kit")
        rows.append((
            f["oc"], prov, rubro,
            serial_excel(f["fecha_oc"]) if f.get("fecha_oc") else None,
            serial_excel(f["fecha_solicitud"]) if f.get("fecha_solicitud") else None,
            serial_excel(f["fecha_turno"]) if f.get("fecha_turno") else None,
            serial_excel(f["fecha_portal"]) if f.get("fecha_portal") else None,
            f.get("unidades"), f.get("sku") or None, f.get("bultos"), carga_id,
        ))
    conn.executemany(
        """
        INSERT INTO lead_time_oc (
            oc, proveedor_codigo, rubro_codigo,
            fecha_oc, fecha_solicitud, fecha_turno, fecha_portal,
            unidades, sku, bultos, carga_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(oc, proveedor_codigo) DO UPDATE SET
            rubro_codigo = COALESCE(excluded.rubro_codigo, rubro_codigo),
            fecha_oc = COALESCE(excluded.fecha_oc, fecha_oc),
            fecha_solicitud = COALESCE(excluded.fecha_solicitud, fecha_solicitud),
            fecha_turno = COALESCE(excluded.fecha_turno, fecha_turno),
            fecha_portal = COALESCE(excluded.fecha_portal, fecha_portal),
            unidades = excluded.unidades,
            sku = COALESCE(excluded.sku, sku),
            bultos = excluded.bultos,
            carga_id = excluded.carga_id;
        """,
        rows,
    )
    return {"insertadas": len(rows)}


# ---------------------------------------------------------------------------
# KPI Buffer → ingreso_buffer
# ---------------------------------------------------------------------------


def cargar_kpi_buffer(resultado: LecturaResultado, conn: sqlite3.Connection,
                      carga_id: int, resolver: Resolver) -> dict[str, Any]:
    rows = []
    for f in resultado.filas:
        prov = resolver.proveedor_upsert(f["proveedor_txt"])
        rows.append((
            f["oc"], prov, f["entregado"],
            serial_excel(f["fecha_ingreso"]) if f.get("fecha_ingreso") else None,
            serial_excel(f["fecha_verificacion"]) if f.get("fecha_verificacion") else None,
            f.get("unidades"), f.get("bultos"), carga_id,
        ))
    conn.executemany(
        """
        INSERT INTO ingreso_buffer (
            oc, proveedor_codigo, entregado, fecha_ingreso, fecha_verificacion,
            unidades, bultos, carga_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(oc, proveedor_codigo) DO UPDATE SET
            entregado = excluded.entregado,
            fecha_ingreso = COALESCE(excluded.fecha_ingreso, fecha_ingreso),
            fecha_verificacion = COALESCE(excluded.fecha_verificacion, fecha_verificacion),
            unidades = excluded.unidades,
            bultos = excluded.bultos,
            carga_id = excluded.carga_id;
        """,
        rows,
    )
    return {"insertadas": len(rows)}


# ---------------------------------------------------------------------------
# Presupuesto → presupuesto (upsert por mes × rubro)
# ---------------------------------------------------------------------------


def cargar_presupuesto(resultado: LecturaResultado, conn: sqlite3.Connection,
                       carga_id: int, resolver: Resolver) -> dict[str, Any]:
    rows = []
    sin_rubro = 0
    for f in resultado.filas:
        rubro = resolver.rubro(f["rubro_txt"], "kit")
        if not rubro:
            sin_rubro += 1
            continue
        rows.append((f["mes"], rubro, f["monto"], f["estado"]))
    conn.executemany(
        """
        INSERT INTO presupuesto (mes, rubro_codigo, monto, estado)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(mes, rubro_codigo) DO UPDATE SET
            monto = excluded.monto,
            estado = excluded.estado;
        """,
        rows,
    )
    return {"insertadas": len(rows), "sin_rubro": sin_rubro}


# ---------------------------------------------------------------------------
# Stubs: niveles_fmg, plazos_pago (no hay lector real todavía)
# ---------------------------------------------------------------------------


def cargar_stub(resultado: LecturaResultado, conn: sqlite3.Connection,
                carga_id: int, resolver: Resolver) -> dict[str, Any]:
    return {"pendiente": True, "filas": 0}


# ---------------------------------------------------------------------------
# Dispatch table
# ---------------------------------------------------------------------------


_CARGADORES = {
    "stock_bod": cargar_stock_bod,
    "stock_pmc": cargar_stock_pmc,
    "ventas": cargar_ventas,
    "emitidos": cargar_emitidos,
    "forecast": cargar_forecast,
    "fmg": cargar_fmg,
    "kpi_lead_time": cargar_kpi_lead_time,
    "kpi_buffer": cargar_kpi_buffer,
    "presupuesto": cargar_presupuesto,
    "niveles_fmg": cargar_stub,
    "plazos_pago": cargar_stub,
}
