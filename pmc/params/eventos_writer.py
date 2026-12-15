"""Generación y persistencia de eventos de configuración desde la app.

Flujo de un ABM en la UI:
1. El usuario modifica una tabla compartida (Cobertura, Proveedores, Presupuesto, …).
2. La app llama `escribir_evento(tabla, accion, clave, valores)`:
   - Genera un JSON con la firma esperada por `pmc.ingest.eventos`.
   - Nombre: `AAAAMMDD-HHMMSS_<usuario>_<uuid8>.json`.
   - Lo guarda en `PMC/Config/cambios/` (compartido con los otros equipos vía OneDrive).
   - Aplica localmente el evento al instante (sin esperar al próximo ingest).
   - Devuelve el `Path` del archivo y el `ResumenEventos` de la aplicación local.

Si `ONEDRIVE_PMC` no está configurado, la app igual aplica el cambio en la base
local pero NO persiste al disco compartido. En ese caso devuelve `path=None`
y warning explícito.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pmc.config import settings
from pmc.ingest import eventos


ACCIONES_VALIDAS = {"alta", "baja", "modificacion"}

_SIN_CAMBIOS_DIR = object()  # sentinel para "usar settings.cambios"


@dataclass
class ResultadoEscritura:
    archivo: Path | None
    aplicado_local: bool
    motivo_rechazo: str | None = None
    advertencia: str | None = None


def _usuario() -> str:
    try:
        return os.getlogin()
    except OSError:
        return os.environ.get("USERNAME") or os.environ.get("USER") or "desconocido"


def _slug_usuario(nombre: str) -> str:
    """Nombres de usuario en Windows pueden tener espacios o acentos. Normalizamos para el nombre de archivo."""
    base = "".join(c if (c.isalnum() or c in "-_") else "-" for c in nombre)
    return base.strip("-") or "desconocido"


def _nombre_archivo(timestamp: dt.datetime, usuario: str) -> str:
    stamp = timestamp.strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:8]
    return f"{stamp}_{_slug_usuario(usuario)}_{short}.json"


def escribir_evento(
    tabla: str,
    accion: str,
    clave: dict[str, Any],
    valores: dict[str, Any] | None = None,
    usuario: str | None = None,
    cambios_dir: Path | None | object = _SIN_CAMBIOS_DIR,
    db_path: Path | None = None,
) -> ResultadoEscritura:
    """Persiste el evento y lo aplica localmente.

    - `tabla`: una de las que acepta `pmc.ingest.eventos.HANDLERS`.
    - `accion`: `'alta'`, `'baja'`, `'modificacion'`.
    - `clave`: dict con los campos clave (según tabla).
    - `valores`: dict con los campos editables. `None` para `baja`.
    - `cambios_dir`:
        * omitido (default) → usa `settings.cambios` (producción).
        * `Path` → escribe en esa carpeta (tests).
        * `None` → no persiste a disco, solo aplica localmente.
    """
    if accion not in ACCIONES_VALIDAS:
        return ResultadoEscritura(
            archivo=None, aplicado_local=False,
            motivo_rechazo=f"accion inválida: {accion!r}",
        )
    if tabla not in eventos.HANDLERS:
        return ResultadoEscritura(
            archivo=None, aplicado_local=False,
            motivo_rechazo=f"sin handler para tabla {tabla!r}",
        )

    usuario = usuario or _usuario()
    if cambios_dir is _SIN_CAMBIOS_DIR:
        cambios_dir = settings.cambios
    ahora = dt.datetime.now(dt.timezone.utc)
    payload = {
        "tabla": tabla,
        "accion": accion,
        "clave": clave,
        "valores": valores or {},
        "usuario": usuario,
        "timestamp": ahora.isoformat(),
    }

    # 1) Guardar en PMC/Config/cambios/ si está configurado
    archivo = None
    advertencia = None
    if cambios_dir is not None:
        try:
            cambios_dir.mkdir(parents=True, exist_ok=True)
            nombre = _nombre_archivo(ahora, usuario)
            archivo = cambios_dir / nombre
            archivo.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError as e:
            archivo = None
            advertencia = f"No se pudo escribir en {cambios_dir}: {e}. El cambio queda solo local."
    else:
        advertencia = ("ONEDRIVE_PMC no está configurado. El cambio se aplica local "
                       "pero no se replica a los otros equipos.")

    # 2) Aplicar localmente
    if archivo is not None:
        # aplicar_pendientes toma los archivos todavía no aplicados en esa carpeta
        resumen = eventos.aplicar_pendientes(cambios_dir, db_path)
        aplicado = resumen.aplicados > 0 or any(a[0] == archivo.name for a in resumen.rechazados)
        # Si el handler rechazó el archivo recién creado, propagamos el motivo.
        rechazo = next((m for a, m in resumen.rechazados if a == archivo.name), None)
        if rechazo:
            return ResultadoEscritura(
                archivo=archivo, aplicado_local=False,
                motivo_rechazo=rechazo, advertencia=advertencia,
            )
        return ResultadoEscritura(archivo=archivo, aplicado_local=True, advertencia=advertencia)

    # Sin carpeta: aplicamos directo via HANDLERS, registrando en cambio_log/evento_aplicado
    # Usamos un nombre "virtual" con prefijo local- para no chocar con eventos reales.
    nombre_virtual = f"local-{_nombre_archivo(ahora, usuario)}"
    from pmc import db
    conn = db.connect(db_path)
    try:
        handler = eventos.HANDLERS[tabla]
        try:
            with db.transaction(conn):
                handler(conn, accion, clave, valores or {})
                conn.execute(
                    "INSERT INTO evento_aplicado (archivo) VALUES (?);",
                    (nombre_virtual,),
                )
                conn.execute(
                    """
                    INSERT INTO cambio_log
                        (archivo, tabla, accion, clave_json, valores_json, usuario, ts_evento)
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        nombre_virtual, tabla, accion,
                        json.dumps(clave, ensure_ascii=False),
                        json.dumps(valores or {}, ensure_ascii=False),
                        usuario, payload["timestamp"],
                    ),
                )
            return ResultadoEscritura(archivo=None, aplicado_local=True, advertencia=advertencia)
        except Exception as e:  # noqa: BLE001
            return ResultadoEscritura(
                archivo=None, aplicado_local=False,
                motivo_rechazo=f"handler falló: {e}", advertencia=advertencia,
            )
    finally:
        conn.close()
