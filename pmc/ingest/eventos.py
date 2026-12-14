"""Aplicación de eventos de configuración compartidos entre equipos.

Diseño (CLAUDE.md §6, 14/12/26):
- Cada cambio se guarda como un archivo JSON en `PMC/Config/cambios/`
  (`AAAAMMDD-HHMMSS_<usuario>_<uuid>.json`). Append-only; OneDrive no genera conflictos.
- Cada PC procesa los archivos que todavía no aplicó (registrados por nombre en
  `evento_aplicado`). Orden: por `timestamp` del contenido, tie-break por nombre.
- Idempotente: aplicar dos veces el mismo archivo no cambia la base.

Formato del archivo:

    {
      "tabla": "cobertura_rubro_prov",
      "accion": "alta" | "baja" | "modificacion",
      "clave": {<campos clave>},
      "valores": {<campos editables>},
      "usuario": "juan",
      "timestamp": "2026-12-14T15:23:00+00:00"
    }

Tablas soportadas:
- `param` — clave=(clave, nivel, nivel_valor), valores=(valor)
- `cobertura_rubro_prov` — clave=(rubro_codigo, proveedor_codigo), valores=(meses)
- `param_proveedor_cond` — clave=(proveedor_codigo),
    valores=(plazo_habiles, verificacion_habiles, pago_terms, pago_metodo)
- `marcas_sin_reposicion` — clave=(marca_codigo), valores=(activa)
- `esenciales` — clave=(sku, local_codigo), valores=(minimo, desde, hasta)
- `presupuesto` — clave=(mes, rubro_codigo), valores=(monto, estado)
- `fmg_minimo` — clave=(local_codigo, sku), valores=(minimo). Update sobre la última versión.
- `fmg_familia_minimo` — clave=(local_codigo, familia), valores=(minimo). Idem.
- `fmg_familia_sku` — clave=(familia, sku), valores=(confirmado_por)
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from pmc import db
from pmc.config import settings

ACCIONES_VALIDAS = {"alta", "baja", "modificacion"}


@dataclass(frozen=True)
class Evento:
    archivo: str
    tabla: str
    accion: str
    clave: dict
    valores: dict
    usuario: str
    timestamp: str  # ISO-8601


@dataclass
class ResumenEventos:
    aplicados: int = 0
    saltados: int = 0        # ya estaban en evento_aplicado
    rechazados: list[tuple[str, str]] = None  # (archivo, motivo)

    def __post_init__(self):
        if self.rechazados is None:
            self.rechazados = []


# ---------------------------------------------------------------------------
# Lectura y validación de archivos
# ---------------------------------------------------------------------------


def _leer_evento(path: Path) -> Evento | tuple[None, str]:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        return None, f"JSON inválido: {e}"

    faltantes = [k for k in ("tabla", "accion", "clave", "usuario", "timestamp") if k not in data]
    if faltantes:
        return None, f"Faltan campos: {faltantes}"
    if data["accion"] not in ACCIONES_VALIDAS:
        return None, f"accion inválida: {data['accion']!r}"
    if not isinstance(data["clave"], dict):
        return None, "`clave` debe ser objeto"
    valores = data.get("valores", {})
    if not isinstance(valores, dict):
        return None, "`valores` debe ser objeto"

    return Evento(
        archivo=path.name,
        tabla=str(data["tabla"]),
        accion=str(data["accion"]),
        clave=data["clave"],
        valores=valores,
        usuario=str(data["usuario"]),
        timestamp=str(data["timestamp"]),
    )


# ---------------------------------------------------------------------------
# Handlers por tabla
# ---------------------------------------------------------------------------


Handler = Callable[[sqlite3.Connection, str, dict, dict], None]


def _upsert_param(conn, accion, clave, valores):
    k_clave = clave.get("clave")
    nivel = clave.get("nivel", "total")
    nivel_valor = clave.get("nivel_valor", "")
    if not k_clave:
        raise ValueError("param requiere clave.clave")
    if accion == "baja":
        conn.execute(
            "DELETE FROM param WHERE clave = ? AND nivel = ? AND nivel_valor = ?;",
            (k_clave, nivel, nivel_valor),
        )
        return
    valor = valores.get("valor")
    conn.execute(
        """
        INSERT INTO param (clave, nivel, nivel_valor, valor, updated_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        ON CONFLICT(clave, nivel, nivel_valor) DO UPDATE SET
            valor = excluded.valor, updated_at = datetime('now');
        """,
        (k_clave, nivel, nivel_valor, json.dumps(valor)),
    )


def _upsert_cobertura(conn, accion, clave, valores):
    rubro = clave.get("rubro_codigo")
    prov = clave.get("proveedor_codigo")
    if not rubro or not prov:
        raise ValueError("cobertura_rubro_prov requiere rubro_codigo y proveedor_codigo")
    if accion == "baja":
        conn.execute(
            "DELETE FROM cobertura_rubro_prov WHERE rubro_codigo = ? AND proveedor_codigo = ?;",
            (rubro, prov),
        )
        return
    meses = valores.get("meses")
    if meses is None:
        raise ValueError("cobertura_rubro_prov requiere valores.meses")
    conn.execute(
        """
        INSERT INTO cobertura_rubro_prov (rubro_codigo, proveedor_codigo, meses)
        VALUES (?, ?, ?)
        ON CONFLICT(rubro_codigo, proveedor_codigo) DO UPDATE SET meses = excluded.meses;
        """,
        (rubro, prov, float(meses)),
    )


def _upsert_prov_cond(conn, accion, clave, valores):
    prov = clave.get("proveedor_codigo")
    if not prov:
        raise ValueError("param_proveedor_cond requiere proveedor_codigo")
    if accion == "baja":
        # No borramos la fila: reset de overrides.
        conn.execute(
            """
            UPDATE param_proveedor_cond SET
                plazo_habiles = NULL, verificacion_habiles = NULL,
                pago_terms = NULL, pago_metodo = NULL, override_app = 0
            WHERE proveedor_codigo = ?;
            """,
            (prov,),
        )
        return
    # Asegurar que el proveedor exista
    conn.execute(
        "INSERT OR IGNORE INTO proveedor (codigo, nombre) VALUES (?, ?);",
        (prov, prov),
    )
    plazo_h = valores.get("plazo_habiles")
    verif_h = valores.get("verificacion_habiles")
    terms = valores.get("pago_terms")
    metodo = valores.get("pago_metodo")
    conn.execute(
        """
        INSERT INTO param_proveedor_cond (
            proveedor_codigo, plazo_habiles, verificacion_habiles,
            pago_terms, pago_metodo, override_app
        ) VALUES (?, ?, ?, ?, ?, 1)
        ON CONFLICT(proveedor_codigo) DO UPDATE SET
            plazo_habiles = COALESCE(excluded.plazo_habiles, plazo_habiles),
            verificacion_habiles = COALESCE(excluded.verificacion_habiles, verificacion_habiles),
            pago_terms = COALESCE(excluded.pago_terms, pago_terms),
            pago_metodo = COALESCE(excluded.pago_metodo, pago_metodo),
            override_app = 1;
        """,
        (prov, plazo_h, verif_h, terms, metodo),
    )


def _upsert_marca_sin_rep(conn, accion, clave, valores):
    marca = clave.get("marca_codigo")
    if not marca:
        raise ValueError("marcas_sin_reposicion requiere marca_codigo")
    if accion == "baja":
        conn.execute("UPDATE marcas_sin_reposicion SET activa = 0 WHERE marca_codigo = ?;", (marca,))
        return
    activa = 1 if valores.get("activa", True) else 0
    conn.execute(
        "INSERT OR IGNORE INTO marca (codigo, nombre) VALUES (?, ?);",
        (marca, marca),
    )
    conn.execute(
        """
        INSERT INTO marcas_sin_reposicion (marca_codigo, activa) VALUES (?, ?)
        ON CONFLICT(marca_codigo) DO UPDATE SET activa = excluded.activa;
        """,
        (marca, activa),
    )


def _upsert_esenciales(conn, accion, clave, valores):
    sku = clave.get("sku")
    local = clave.get("local_codigo")
    if not sku or not local:
        raise ValueError("esenciales requiere sku y local_codigo")
    if accion == "baja":
        conn.execute("DELETE FROM esenciales WHERE sku = ? AND local_codigo = ?;", (sku, local))
        return
    minimo = valores.get("minimo")
    if minimo is None:
        raise ValueError("esenciales requiere valores.minimo")
    conn.execute(
        """
        INSERT INTO esenciales (sku, local_codigo, minimo, desde, hasta) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(sku, local_codigo) DO UPDATE SET
            minimo = excluded.minimo,
            desde = excluded.desde,
            hasta = excluded.hasta;
        """,
        (sku, local, float(minimo), valores.get("desde"), valores.get("hasta")),
    )


def _upsert_presupuesto(conn, accion, clave, valores):
    mes = clave.get("mes")
    rubro = clave.get("rubro_codigo")
    if mes is None or not rubro:
        raise ValueError("presupuesto requiere mes y rubro_codigo")
    if accion == "baja":
        conn.execute("DELETE FROM presupuesto WHERE mes = ? AND rubro_codigo = ?;", (int(mes), rubro))
        return
    monto = valores.get("monto")
    estado = valores.get("estado", "CARGADO")
    if monto is None:
        raise ValueError("presupuesto requiere valores.monto")
    conn.execute(
        """
        INSERT INTO presupuesto (mes, rubro_codigo, monto, estado) VALUES (?, ?, ?, ?)
        ON CONFLICT(mes, rubro_codigo) DO UPDATE SET
            monto = excluded.monto,
            estado = excluded.estado;
        """,
        (int(mes), rubro, float(monto), estado),
    )


def _fmg_version_actual(conn) -> int | None:
    row = conn.execute("SELECT MAX(version) AS v FROM fmg;").fetchone()
    return row["v"] if row and row["v"] is not None else None


def _upsert_fmg_minimo(conn, accion, clave, valores):
    """Actualiza el mínimo del SKU×local en la última versión de FMG."""
    sku = clave.get("sku")
    local = clave.get("local_codigo")
    if not sku or not local:
        raise ValueError("fmg_minimo requiere sku y local_codigo")
    v = _fmg_version_actual(conn)
    if v is None:
        raise ValueError("No hay versiones de FMG: cargá un archivo FMG antes")
    if accion == "baja":
        conn.execute(
            "UPDATE fmg SET minimo = NULL WHERE version = ? AND local_codigo = ? AND sku = ?;",
            (v, local, sku),
        )
        return
    minimo = valores.get("minimo")
    if minimo is None:
        raise ValueError("fmg_minimo requiere valores.minimo")
    # Upsert — si la combinación no existe (ej. SKU no estaba en el archivo), la creamos.
    conn.execute(
        """
        INSERT INTO fmg (version, local_codigo, sku, es_generico, descripcion_generica, minimo)
        VALUES (?, ?, ?, 0, '', ?)
        ON CONFLICT(version, local_codigo, sku) DO UPDATE SET minimo = excluded.minimo;
        """,
        (v, local, sku, float(minimo)),
    )


def _upsert_fmg_familia_minimo(conn, accion, clave, valores):
    familia = clave.get("familia")
    local = clave.get("local_codigo")
    if not familia or not local:
        raise ValueError("fmg_familia_minimo requiere familia y local_codigo")
    v = _fmg_version_actual(conn)
    if v is None:
        raise ValueError("No hay versiones de FMG")
    if accion == "baja":
        conn.execute(
            "UPDATE fmg_familia SET minimo = NULL WHERE version = ? AND local_codigo = ? AND familia = ?;",
            (v, local, familia),
        )
        return
    minimo = valores.get("minimo")
    if minimo is None:
        raise ValueError("fmg_familia_minimo requiere valores.minimo")
    conn.execute(
        """
        INSERT INTO fmg_familia (version, local_codigo, familia, minimo, descripcion_generica)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(version, local_codigo, familia) DO UPDATE SET minimo = excluded.minimo;
        """,
        (v, local, familia, float(minimo), valores.get("descripcion_generica", familia)),
    )


def _upsert_fmg_familia_sku(conn, accion, clave, valores):
    familia = clave.get("familia")
    sku = clave.get("sku")
    if not familia or not sku:
        raise ValueError("fmg_familia_sku requiere familia y sku")
    if accion == "baja":
        conn.execute("DELETE FROM fmg_familia_sku WHERE familia = ? AND sku = ?;", (familia, sku))
        return
    usuario = valores.get("confirmado_por", "desconocido")
    conn.execute(
        """
        INSERT INTO fmg_familia_sku (familia, sku, confirmado_por)
        VALUES (?, ?, ?)
        ON CONFLICT(familia, sku) DO UPDATE SET confirmado_por = excluded.confirmado_por;
        """,
        (familia, sku, usuario),
    )


HANDLERS: dict[str, Handler] = {
    "param": _upsert_param,
    "cobertura_rubro_prov": _upsert_cobertura,
    "param_proveedor_cond": _upsert_prov_cond,
    "marcas_sin_reposicion": _upsert_marca_sin_rep,
    "esenciales": _upsert_esenciales,
    "presupuesto": _upsert_presupuesto,
    "fmg_minimo": _upsert_fmg_minimo,
    "fmg_familia_minimo": _upsert_fmg_familia_minimo,
    "fmg_familia_sku": _upsert_fmg_familia_sku,
}


# ---------------------------------------------------------------------------
# API principal
# ---------------------------------------------------------------------------


def _aplicados_previos(conn) -> set[str]:
    rows = conn.execute("SELECT archivo FROM evento_aplicado;").fetchall()
    return {r["archivo"] for r in rows}


def aplicar_pendientes(
    cambios_dir: Path | None = None,
    db_path: Path | None = None,
) -> ResumenEventos:
    """Aplica los archivos de `cambios_dir` que todavía no están en `evento_aplicado`.

    Si `cambios_dir` es None, usa `settings.cambios`. Si no existe o está vacío, no hace nada.
    """
    cambios_dir = cambios_dir or settings.cambios
    resumen = ResumenEventos()
    if not cambios_dir or not cambios_dir.exists():
        return resumen

    conn = db.connect(db_path)
    try:
        aplicados = _aplicados_previos(conn)
        # Leer todos y ordenar por (timestamp, archivo)
        eventos: list[Evento] = []
        for path in sorted(cambios_dir.iterdir()):
            if path.suffix.lower() != ".json" or not path.is_file():
                continue
            if path.name in aplicados:
                resumen.saltados += 1
                continue
            parsed = _leer_evento(path)
            if isinstance(parsed, Evento):
                eventos.append(parsed)
            else:
                _, motivo = parsed
                resumen.rechazados.append((path.name, motivo))
        eventos.sort(key=lambda e: (e.timestamp, e.archivo))

        for ev in eventos:
            handler = HANDLERS.get(ev.tabla)
            if handler is None:
                resumen.rechazados.append((ev.archivo, f"Sin handler para tabla {ev.tabla!r}"))
                continue
            try:
                with db.transaction(conn):
                    handler(conn, ev.accion, ev.clave, ev.valores)
                    conn.execute(
                        """
                        INSERT INTO evento_aplicado (archivo) VALUES (?);
                        """,
                        (ev.archivo,),
                    )
                    conn.execute(
                        """
                        INSERT INTO cambio_log
                            (archivo, tabla, accion, clave_json, valores_json,
                             usuario, ts_evento)
                        VALUES (?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            ev.archivo, ev.tabla, ev.accion,
                            json.dumps(ev.clave, ensure_ascii=False),
                            json.dumps(ev.valores, ensure_ascii=False),
                            ev.usuario, ev.timestamp,
                        ),
                    )
                resumen.aplicados += 1
            except Exception as e:
                resumen.rechazados.append((ev.archivo, f"Error al aplicar: {e}"))

        return resumen
    finally:
        conn.close()
