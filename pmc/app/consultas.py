"""Consultas SQL reutilizadas por las páginas de la app.

Cada función devuelve `list[sqlite3.Row]` o un dict. La app las pinta como tabla;
los tests se montan sobre estas funciones (son determinísticas y no dependen de UI).
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from typing import Any

EP = dt.date(1899, 12, 30)


def _fecha(serial: Any) -> str | None:
    if serial is None:
        return None
    try:
        return (EP + dt.timedelta(days=int(float(serial)))).isoformat()
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Estado del sistema (home)
# ---------------------------------------------------------------------------


def resumen_estado(conn: sqlite3.Connection) -> dict[str, Any]:
    """KPIs para la pantalla Inicio."""
    def _count(sql: str, *args) -> int:
        row = conn.execute(sql, args).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    ultima_corrida = conn.execute(
        "SELECT id, mes_pmc, fecha_corte, inicio, fin, estado FROM corrida ORDER BY id DESC LIMIT 1;"
    ).fetchone()
    return {
        "corridas_total": _count("SELECT COUNT(*) FROM corrida;"),
        "ultima_corrida": dict(ultima_corrida) if ultima_corrida else None,
        "cargas_total": _count("SELECT COUNT(*) FROM carga;"),
        "cargas_ok_7d": _count(
            "SELECT COUNT(*) FROM carga WHERE estado='ok' AND ts_ejecucion >= datetime('now','-7 days');"
        ),
        "cargas_error_7d": _count(
            "SELECT COUNT(*) FROM carga WHERE estado='error' AND ts_ejecucion >= datetime('now','-7 days');"
        ),
        "oc_abiertas": _count("SELECT COUNT(*) FROM oc_linea WHERE estado='abierta';"),
        "oc_no_informadas": _count("SELECT COUNT(*) FROM oc_linea WHERE estado='no_informada';"),
        "oc_confirmar": _count("SELECT COUNT(*) FROM oc_linea WHERE confirmar=1 AND fecha_reestimada IS NULL;"),
        "productos": _count("SELECT COUNT(*) FROM producto;"),
        "sku_sin_clasificar": _count("SELECT COUNT(*) FROM producto WHERE modalidad='Sin clasificar';"),
        "eventos_aplicados": _count("SELECT COUNT(*) FROM evento_aplicado;"),
    }


# ---------------------------------------------------------------------------
# Página Cargas
# ---------------------------------------------------------------------------


def listado_cargas(conn: sqlite3.Connection, limite: int = 500) -> list[dict]:
    rows = conn.execute(
        f"""
        SELECT id, tipo, archivo, fecha_corte, filas_ok, filas_rechazo,
               estado, mensaje, ts_ejecucion
        FROM carga ORDER BY id DESC LIMIT {int(limite)};
        """
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["archivo_nombre"] = d["archivo"].rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
        d["fecha_corte_iso"] = _fecha(d["fecha_corte"])
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Página Calidad de datos
# ---------------------------------------------------------------------------


def sku_sin_costo(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT p.sku, p.descripcion, p.rubro_codigo, p.proveedor_codigo, p.marca_codigo,
               p.modalidad, p.activo,
               COALESCE((SELECT SUM(cantidad) FROM stock_foto sf WHERE sf.sku = p.sku), 0) AS stock_total,
               COALESCE((SELECT SUM(unidades) FROM venta_mensual vm WHERE vm.sku = p.sku), 0) AS unidades_vendidas
        FROM producto p
        WHERE p.modalidad = 'Sin clasificar' AND p.activo = 1
        ORDER BY stock_total DESC, p.sku;
        """
    ).fetchall()
    return [dict(r) for r in rows]


def oc_no_informadas(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT oc.oc, oc.sku, p.descripcion, oc.destino,
               oc.fecha_oc, oc.cantidad_pedida, oc.pendiente, oc.costo,
               oc.proveedor_codigo, oc.rubro_codigo, oc.ultima_carga_id
        FROM oc_linea oc LEFT JOIN producto p ON p.sku = oc.sku
        WHERE oc.estado = 'no_informada'
        ORDER BY oc.fecha_oc DESC, oc.oc, oc.sku;
        """
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["fecha_oc_iso"] = _fecha(d["fecha_oc"])
        d["monto_pendiente"] = (d["pendiente"] or 0) * (d["costo"] or 0)
        out.append(d)
    return out


def oc_confirmar_sin_reestimada(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT oc.oc, oc.sku, p.descripcion, oc.destino, oc.fecha_oc, oc.cantidad_pedida,
               oc.pendiente, oc.costo, oc.proveedor_codigo
        FROM oc_linea oc LEFT JOIN producto p ON p.sku = oc.sku
        WHERE oc.confirmar = 1 AND oc.fecha_reestimada IS NULL
          AND oc.estado NOT IN ('cerrada', 'anulada')
        ORDER BY oc.fecha_oc, oc.oc;
        """
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["fecha_oc_iso"] = _fecha(d["fecha_oc"])
        out.append(d)
    return out


def familias_sin_sku(conn: sqlite3.Connection) -> list[dict]:
    """Familias con mínimo cargado que no tienen ningún SKU asignado en `fmg_familia_sku`."""
    row = conn.execute("SELECT MAX(version) AS v FROM fmg_familia;").fetchone()
    if not row or row["v"] is None:
        return []
    version = int(row["v"])
    rows = conn.execute(
        """
        SELECT ff.local_codigo, ff.familia, ff.minimo, ff.descripcion_generica,
               (SELECT COUNT(*) FROM fmg_familia_sku s WHERE s.familia = ff.familia) AS sku_asignados
        FROM fmg_familia ff
        WHERE ff.version = ? AND ff.minimo IS NOT NULL
        ORDER BY sku_asignados ASC, ff.local_codigo, ff.familia;
        """,
        (version,),
    ).fetchall()
    return [dict(r) for r in rows if int(r["sku_asignados"]) == 0]


def resumen_calidad(conn: sqlite3.Connection) -> dict[str, int]:
    """Contadores para los badges de la pantalla Calidad."""
    return {
        "sku_sin_costo": len(sku_sin_costo(conn)),
        "oc_no_informadas": len(oc_no_informadas(conn)),
        "oc_confirmar": len(oc_confirmar_sin_reestimada(conn)),
        "familias_sin_sku": len(familias_sin_sku(conn)),
    }
