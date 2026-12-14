"""Consultas SQL reutilizadas por las páginas de la app.

Cada función devuelve `list[sqlite3.Row]` o un dict. La app las pinta como tabla;
los tests se montan sobre estas funciones (son determinísticas y no dependen de UI).
"""
from __future__ import annotations

import datetime as dt
import json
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


# ---------------------------------------------------------------------------
# Página Parámetros
# ---------------------------------------------------------------------------


def cobertura_lista(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT rubro_codigo, proveedor_codigo, meses FROM cobertura_rubro_prov "
        "ORDER BY rubro_codigo, proveedor_codigo;"
    ).fetchall()
    return [dict(r) for r in rows]


def proveedores_lista(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT p.codigo AS proveedor,
               c.plazo_dias, c.verificacion_dias,
               c.plazo_habiles, c.verificacion_habiles,
               c.pago_terms, c.pago_metodo, c.override_app
        FROM proveedor p
        LEFT JOIN param_proveedor_cond c ON c.proveedor_codigo = p.codigo
        ORDER BY p.codigo;
        """
    ).fetchall()
    return [dict(r) for r in rows]


def presupuesto_lista(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT mes, rubro_codigo, monto, estado FROM presupuesto "
        "ORDER BY mes DESC, rubro_codigo;"
    ).fetchall()
    return [dict(r) for r in rows]


def esenciales_lista(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT sku, local_codigo, minimo, desde, hasta FROM esenciales "
        "ORDER BY sku, local_codigo;"
    ).fetchall()
    return [dict(r) for r in rows]


def rubros_codigos(conn: sqlite3.Connection) -> list[str]:
    return [r["codigo"] for r in conn.execute(
        "SELECT codigo FROM rubro WHERE incluido_pmc = 1 ORDER BY codigo;"
    )]


def locales_codigos(conn: sqlite3.Connection) -> list[str]:
    return [r["codigo"] for r in conn.execute(
        "SELECT codigo FROM local WHERE incluido_pmc = 1 AND tipo = 'local' ORDER BY codigo;"
    )]


def proveedores_codigos(conn: sqlite3.Connection) -> list[str]:
    return [r["codigo"] for r in conn.execute("SELECT codigo FROM proveedor ORDER BY codigo;")]


def params_nivel_total(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT clave, valor, updated_at FROM param WHERE nivel = 'total' ORDER BY clave;"
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["valor_decoded"] = json.loads(d["valor"]) if d["valor"] else None
        except (TypeError, ValueError):
            d["valor_decoded"] = d["valor"]
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Página Historial
# ---------------------------------------------------------------------------


def cambio_log(conn: sqlite3.Connection, usuario: str | None = None,
               tabla: str | None = None, limite: int = 500) -> list[dict]:
    sql = [
        "SELECT id, archivo, tabla, accion, clave_json, valores_json, usuario,"
        " ts_evento, ts_aplicado FROM cambio_log WHERE 1=1"
    ]
    args: list = []
    if usuario:
        sql.append(" AND usuario = ?")
        args.append(usuario)
    if tabla:
        sql.append(" AND tabla = ?")
        args.append(tabla)
    sql.append(f" ORDER BY ts_evento DESC LIMIT {int(limite)};")
    rows = conn.execute("".join(sql), args).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Página Corridas
# ---------------------------------------------------------------------------


def corridas_lista(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT c.id, c.mes_pmc, c.fecha_corte, c.inicio, c.fin, c.estado,
               c.es_referencia, c.nota,
               COALESCE((SELECT COUNT(*) FROM resultado r WHERE r.corrida_id = c.id AND r.bloque='PMC'), 0) AS lineas_pmc
        FROM corrida c ORDER BY c.id DESC LIMIT 200;
        """
    ).fetchall()
    return [dict(r) for r in rows]


def totales_corrida(conn: sqlite3.Connection, corrida_id: int) -> dict:
    """Sumatoria por bloque PMC: monto $ y unidades totales."""
    monto = 0.0
    unidades = 0
    for r in conn.execute(
        "SELECT valores_json FROM resultado WHERE corrida_id = ? AND bloque = 'PMC';",
        (corrida_id,),
    ):
        fila = json.loads(r["valores_json"])
        # Shape: [supplier, brand, cost, units, issue, dep, terms, method, rubric, id, mode, tramo, source]
        if len(fila) >= 4:
            try:
                monto += float(fila[2] or 0) * float(fila[3] or 0)
                unidades += int(float(fila[3] or 0))
            except (TypeError, ValueError):
                continue
    lineas = conn.execute(
        "SELECT COUNT(*) FROM resultado WHERE corrida_id = ? AND bloque = 'PMC';",
        (corrida_id,),
    ).fetchone()[0]
    return {"monto": monto, "unidades": unidades, "lineas": lineas}


def marcar_referencia(conn: sqlite3.Connection, corrida_id: int, es_referencia: bool) -> None:
    conn.execute(
        "UPDATE corrida SET es_referencia = ? WHERE id = ?;",
        (1 if es_referencia else 0, corrida_id),
    )
    conn.commit()


def comparar_corridas(conn: sqlite3.Connection,
                      corrida_a: int, corrida_b: int) -> dict:
    """Delta entre dos corridas sobre los totales de PMC."""
    a = totales_corrida(conn, corrida_a)
    b = totales_corrida(conn, corrida_b)
    return {
        "a": {"id": corrida_a, **a},
        "b": {"id": corrida_b, **b},
        "delta_monto": b["monto"] - a["monto"],
        "delta_unidades": b["unidades"] - a["unidades"],
        "delta_lineas": b["lineas"] - a["lineas"],
    }


# ---------------------------------------------------------------------------
# Página Resultados
# ---------------------------------------------------------------------------


def bloque_corrida(conn: sqlite3.Connection, corrida_id: int, bloque: str,
                   limite: int | None = None) -> list[list[Any]]:
    """Devuelve el bloque como lista de listas (ya deserializado desde JSON)."""
    sql = (
        "SELECT valores_json FROM resultado "
        "WHERE corrida_id = ? AND bloque = ? ORDER BY orden"
    )
    if limite:
        sql += f" LIMIT {int(limite)}"
    sql += ";"
    out: list[list[Any]] = []
    for r in conn.execute(sql, (corrida_id, bloque)):
        out.append(json.loads(r["valores_json"]))
    return out


def bloques_disponibles(conn: sqlite3.Connection, corrida_id: int) -> dict[str, int]:
    """Nombre del bloque → cantidad de filas en la corrida."""
    rows = conn.execute(
        "SELECT bloque, COUNT(*) AS n FROM resultado WHERE corrida_id = ? GROUP BY bloque;",
        (corrida_id,),
    ).fetchall()
    return {r["bloque"]: int(r["n"]) for r in rows}


# ---------------------------------------------------------------------------
# Página Familias FMG
# ---------------------------------------------------------------------------


def _tokenizar(txt: str) -> list[str]:
    import re
    if not txt:
        return []
    # Partimos por espacios y descartamos palabras muy cortas / genéricas
    stop = {"DE", "LA", "EL", "LAS", "LOS", "Y", "A", "EN", "CON",
            "DEL", "PARA", "POR", "SIN", "SOBRE"}
    tokens = re.findall(r"[A-Za-zÁ-Úá-ú0-9]+", txt.upper())
    return [t for t in tokens if len(t) >= 3 and t not in stop]


def sugerir_sku_para_familia(conn: sqlite3.Connection, familia: str,
                             descripcion: str = "",
                             limite: int = 20) -> list[dict]:
    """Devuelve candidatos SKU para una familia según marca + tokens de descripción.

    Heurística:
    1. Tokens de la descripción de la familia → busca productos con esos tokens en
       `marca_codigo` (primero) y en `descripcion` (después).
    2. Excluye SKU ya asignados a OTRA familia (ambiguo), permite los ya asignados a
       esta misma familia (los mostramos en orden).
    3. Ordena por score (marca match pesa 3, descripción match pesa 1).
    """
    tokens = _tokenizar(f"{familia} {descripcion}")
    if not tokens:
        return []
    # Candidatos: productos activos
    productos = conn.execute(
        "SELECT sku, descripcion, rubro_codigo, proveedor_codigo, marca_codigo "
        "FROM producto WHERE activo = 1;"
    ).fetchall()
    # SKU asignados a otras familias → excluimos
    asignados_otros: set[str] = set()
    asignados_esta: set[str] = set()
    for r in conn.execute("SELECT familia, sku FROM fmg_familia_sku;"):
        if r["familia"] == familia:
            asignados_esta.add(r["sku"])
        else:
            asignados_otros.add(r["sku"])

    out = []
    for p in productos:
        if p["sku"] in asignados_otros:
            continue
        marca = (p["marca_codigo"] or "").upper()
        desc = (p["descripcion"] or "").upper()
        score = 0
        matched_tokens: list[str] = []
        for tok in tokens:
            if tok in marca:
                score += 3
                matched_tokens.append(tok)
            elif tok in desc:
                score += 1
                matched_tokens.append(tok)
        if score == 0:
            continue
        out.append({
            "sku": p["sku"],
            "descripcion": p["descripcion"],
            "marca": p["marca_codigo"],
            "proveedor": p["proveedor_codigo"],
            "rubro": p["rubro_codigo"],
            "score": score,
            "tokens": ",".join(matched_tokens),
            "ya_asignado": p["sku"] in asignados_esta,
        })
    out.sort(key=lambda x: (-x["score"], not x["ya_asignado"], x["sku"]))
    return out[:limite]


def familias_pendientes(conn: sqlite3.Connection) -> list[dict]:
    """Todas las familias de la última versión, con cantidad de SKU asignados."""
    row = conn.execute("SELECT MAX(version) AS v FROM fmg_familia;").fetchone()
    if not row or row["v"] is None:
        return []
    version = int(row["v"])
    rows = conn.execute(
        """
        SELECT ff.local_codigo, ff.familia, ff.minimo, ff.descripcion_generica,
               (SELECT COUNT(*) FROM fmg_familia_sku s WHERE s.familia = ff.familia) AS sku_asignados
        FROM fmg_familia ff
        WHERE ff.version = ?
        ORDER BY sku_asignados ASC, ff.local_codigo, ff.familia;
        """,
        (version,),
    ).fetchall()
    return [dict(r) for r in rows]
