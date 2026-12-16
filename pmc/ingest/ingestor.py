"""Orquestador del ingest.

Flujo (cada PC, al abrir la app o tocar "Actualizar"):
1. `detectar(Entrada)` → `list[Tarea]` ordenadas por dependencia (§3.4).
2. Por cada tarea: abrir fila en `carga`, correr `lector.leer`, `cargar.cargar`, cerrar.
   - Si el lector tira `RechazoArchivo`, la fila de `carga` queda `estado='error'` y
     se muestra en la app (sin tocar nada en la carpeta compartida).
3. Aplicar los eventos pendientes de `PMC/Config/cambios/`.

CLI: `python -m pmc.ingest`.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pmc import db
from pmc.config import settings

from . import cargar as cargar_mod
from . import detectar as detectar_mod
from . import eventos as eventos_mod
from .lectores import (
    LecturaResultado, RechazoArchivo,
    emitidos, fmg, forecast, kpi_buffer, kpi_lead_time,
    niveles_fmg, plazos_pago, presupuesto, stock_bod, stock_pmc, ventas,
    serial_excel,
)


LECTORES = {
    "stock_bod": stock_bod.leer,
    "stock_pmc": stock_pmc.leer,
    "ventas": ventas.leer,
    "emitidos": emitidos.leer,
    "forecast": forecast.leer,
    "fmg": fmg.leer,
    "kpi_lead_time": kpi_lead_time.leer,
    "kpi_buffer": kpi_buffer.leer,
    "presupuesto": presupuesto.leer,
    "niveles_fmg": niveles_fmg.leer,
    "plazos_pago": plazos_pago.leer,
}


@dataclass
class ResumenArchivo:
    tipo: str
    archivo: str
    fecha_corte: dt.date
    estado: str              # 'ok' | 'error' | 'ignorado' | 'parcial'
    filas: int = 0
    warnings: list[str] = field(default_factory=list)
    motivo: str | None = None   # cuando estado='error'
    detalles_carga: dict = field(default_factory=dict)


@dataclass
class ResumenIngest:
    procesados: list[ResumenArchivo] = field(default_factory=list)
    rechazados: list[dict] = field(default_factory=list)  # de `detectar` (nombres mal)
    eventos_aplicados: int = 0
    eventos_saltados: int = 0
    eventos_rechazados: list[tuple[str, str]] = field(default_factory=list)

    def tabla(self) -> str:
        lines = [f"Procesados: {len(self.procesados)}"]
        for p in self.procesados:
            marker = "OK" if p.estado == "ok" else p.estado.upper()
            extra = f" ({p.motivo})" if p.motivo else ""
            lines.append(f"  [{marker}] {p.archivo:60s} {p.filas:>7d} filas{extra}")
        if self.rechazados:
            lines.append(f"\nRechazos por nombre: {len(self.rechazados)}")
            for r in self.rechazados:
                lines.append(f"  [REJ] {r['archivo']:60s} {r['motivo']}")
        lines.append(f"\nEventos: aplicados={self.eventos_aplicados} "
                     f"saltados={self.eventos_saltados} rechazados={len(self.eventos_rechazados)}")
        for arch, motivo in self.eventos_rechazados:
            lines.append(f"  [EV-REJ] {arch}: {motivo}")
        return "\n".join(lines)


def _abrir_carga(conn: sqlite3.Connection, tarea: detectar_mod.Tarea) -> int:
    # UPSERT: si ya existe una fila con el mismo (hash, tipo) en estado 'error'
    # (intento previo fallido), la reutilizamos. El detector ya descartó los hashes
    # cargados con éxito (ok/parcial/ignorado), así que acá solo entran los nuevos
    # o los que antes fallaron.
    cur = conn.execute(
        """
        INSERT INTO carga (tipo, archivo, hash_sha256, fecha_corte, estado, mensaje)
        VALUES (?, ?, ?, ?, 'parcial', NULL)
        ON CONFLICT(hash_sha256, tipo) DO UPDATE SET
            archivo = excluded.archivo,
            fecha_corte = excluded.fecha_corte,
            estado = 'parcial',
            mensaje = NULL,
            filas_ok = 0,
            filas_rechazo = 0,
            ts_ejecucion = datetime('now')
        RETURNING id;
        """,
        (tarea.tipo, str(tarea.path), tarea.hash_sha256,
         serial_excel(tarea.fecha_corte)),
    )
    return cur.fetchone()["id"]


def _cerrar_carga(conn: sqlite3.Connection, carga_id: int, estado: str,
                  filas_ok: int, filas_rechazo: int, mensaje: str | None) -> None:
    conn.execute(
        """
        UPDATE carga SET estado = ?, filas_ok = ?, filas_rechazo = ?, mensaje = ?
        WHERE id = ?;
        """,
        (estado, filas_ok, filas_rechazo, mensaje, carga_id),
    )


def _procesar_tarea(conn: sqlite3.Connection, tarea: detectar_mod.Tarea) -> ResumenArchivo:
    res = ResumenArchivo(
        tipo=tarea.tipo,
        archivo=tarea.path.name,
        fecha_corte=tarea.fecha_corte,
        estado="error",
    )
    lector = LECTORES.get(tarea.tipo)
    if lector is None:
        res.motivo = f"Sin lector para tipo {tarea.tipo!r}"
        return res

    # 1) Abrir carga en transacción corta: queda registro aunque el resto falle.
    try:
        with db.transaction(conn):
            carga_id = _abrir_carga(conn, tarea)
    except Exception as e:
        res.motivo = f"No se pudo abrir carga: {e}"
        return res

    # 2) Leer y cargar en otra transacción. Si falla, actualizamos la carga como 'error'.
    try:
        lectura: LecturaResultado = lector(tarea.path, tarea.fecha_corte)
    except RechazoArchivo as e:
        with db.transaction(conn):
            _cerrar_carga(conn, carga_id, "error", 0, 0, e.motivo)
        res.motivo = e.motivo
        return res
    except Exception as e:
        with db.transaction(conn):
            _cerrar_carga(conn, carga_id, "error", 0, 0, f"Error inesperado al leer: {e}")
        res.motivo = f"Error inesperado al leer: {e}"
        return res

    # Stubs (niveles_fmg, plazos_pago): 0 filas con marcador 'pendiente'.
    if not lectura.filas and lectura.resumen.get("pendiente"):
        with db.transaction(conn):
            _cerrar_carga(conn, carga_id, "ignorado", 0, 0, "Lector pendiente de muestra")
        res.estado = "ignorado"
        res.warnings = lectura.warnings
        return res

    try:
        with db.transaction(conn):
            det = cargar_mod.cargar(tarea.tipo, lectura, conn, carga_id)
            _cerrar_carga(conn, carga_id, "ok",
                          lectura.resumen.get("filas_leidas", len(lectura.filas)),
                          lectura.filas_rechazadas, None)
        res.estado = "ok"
        res.filas = len(lectura.filas)
        res.warnings = lectura.warnings
        res.detalles_carga = det
    except Exception as e:
        with db.transaction(conn):
            _cerrar_carga(conn, carga_id, "error", 0, 0, f"Error inesperado al cargar: {e}")
        res.motivo = f"Error inesperado al cargar: {e}"
    return res


def actualizar(
    entrada: Path | None = None,
    cambios: Path | None = None,
    db_path: Path | None = None,
) -> ResumenIngest:
    """Entry point del ingestor. Idempotente: skipea archivos ya procesados."""
    db.migrar(db_path)

    resumen = ResumenIngest()

    deteccion = detectar_mod.detectar(entrada, db_path)
    resumen.rechazados = [
        {"archivo": r.nombre, "motivo": r.motivo} for r in deteccion.rechazos
    ]

    conn = db.connect(db_path)
    try:
        for tarea in deteccion.tareas:
            ra = _procesar_tarea(conn, tarea)
            resumen.procesados.append(ra)
    finally:
        conn.close()

    # Aplicar eventos de configuración (después de datos: así los overrides pisan lo cargado).
    ev = eventos_mod.aplicar_pendientes(cambios, db_path)
    resumen.eventos_aplicados = ev.aplicados
    resumen.eventos_saltados = ev.saltados
    resumen.eventos_rechazados = ev.rechazados

    return resumen


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Ingestor PMC: procesa Entrada/ y cambios/.")
    ap.add_argument("--entrada", type=Path, default=None,
                    help="Override de PMC/Entrada; default = ONEDRIVE_PMC/Entrada")
    ap.add_argument("--cambios", type=Path, default=None,
                    help="Override de PMC/Config/cambios")
    ap.add_argument("--db", type=Path, default=None)
    args = ap.parse_args()

    if args.entrada is None and settings.entrada is None:
        print("No hay ONEDRIVE_PMC configurado en .env y no se pasó --entrada.")
        return 2

    resumen = actualizar(args.entrada, args.cambios, args.db)
    print(resumen.tabla())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
