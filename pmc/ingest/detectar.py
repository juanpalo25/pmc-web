"""Detector de archivos en `PMC/Entrada/`.

Responsabilidades:
1. Match del nombre contra el regex (prefijo + fecha + sufijo opcional ` vN`).
2. Resolución del prefijo a un **tipo canónico** interno (ver `TIPOS`).
3. Dedupe por hash sha-256 + tipo contra la tabla `carga` local (cada PC lleva su propio
   registro; la carpeta compartida no se modifica).
4. Si hay varias versiones para el mismo (tipo, fecha), **gana la de mayor `v`**
   (sin sufijo = v1).
5. Devuelve `list[Tarea]` ordenada por (tipo, fecha_corte).

No lee contenido ni valida estructura — eso lo hacen los lectores en `lectores/`.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from pmc.config import settings

# Regex de nombre de archivo. Un espacio entre prefijo y fecha, sufijo opcional " vN".
NOMBRE_RE = re.compile(
    r"^(?P<tipo>.+?)\s+(?P<fecha>\d{4}-\d{2}-\d{2})(?:\s+v(?P<version>\d+))?\.(?P<ext>xls|xlsx)$",
    re.IGNORECASE,
)

# Prefijos aceptados → tipo canónico interno. El key es lo que el usuario escribe
# en el nombre del archivo (ver docs/GUIA_NOMBRES_ARCHIVOS.md).
# El match es case-insensitive sobre el prefijo pero preserva espacios y guiones.
TIPOS: dict[str, str] = {
    "Bod - Stock por estado de deposito PMC":         "stock_bod",
    "Stock PMC":                                      "stock_pmc",
    "Emitidos vs Entregado PMC":                      "emitidos",
    "Ventas PMC":                                     "ventas",
    "Facturacion_y_unidades por local y rubro":       "forecast",
    "FMG":                                            "fmg",
    "Niveles FMG":                                    "niveles_fmg",
    "KPI Lead Time Ingresos DISA":                    "kpi_lead_time",
    "KPI Volumen Buffer":                             "kpi_buffer",
    "Presupuesto PMC":                                "presupuesto",
    "Plazos de Pago Proveedores":                     "plazos_pago",
}

# Index case-insensitive para resolver un prefijo a tipo canónico.
_TIPOS_CI: dict[str, str] = {k.lower(): v for k, v in TIPOS.items()}

# Archivos a ignorar silenciosamente aunque matcheen el regex (ej.: variantes no usadas).
IGNORAR_PREFIJOS = {"Ventas Detalle ShopGallery - PMC"}

# Orden en el que conviene procesar los tipos para que las FK se resuelvan bien
# (Stock trae rubro/proveedor del SKU; Ventas y Emitidos lo usan).
ORDEN_TIPOS: dict[str, int] = {
    "stock_bod": 10,
    "stock_pmc": 11,
    "ventas": 20,
    "forecast": 30,
    "emitidos": 40,
    "fmg": 50,
    "niveles_fmg": 51,
    "kpi_lead_time": 60,
    "kpi_buffer": 61,
    "presupuesto": 70,
    "plazos_pago": 80,
}


@dataclass(frozen=True)
class Tarea:
    """Un archivo listo para ingestar."""
    path: Path
    tipo: str                 # tipo canónico
    fecha_corte: dt.date      # fecha parseada del nombre
    version: int              # 1 si no tenía sufijo " vN"
    hash_sha256: str
    nombre: str               # path.name, para mensajes


@dataclass(frozen=True)
class Rechazo:
    """Un archivo que no se pudo procesar."""
    path: Path
    nombre: str
    motivo: str


@dataclass(frozen=True)
class DeteccionResultado:
    tareas: list[Tarea]
    rechazos: list[Rechazo]
    ignorados: list[Path]     # archivos que ya estaban en `carga` o quedaron sin usar por versión


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def hash_sha256(path: Path, chunk: int = 65536) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def parse_nombre(nombre: str) -> tuple[str | None, dt.date | None, int, str, str | None]:
    """Devuelve (tipo_canonico, fecha, version, ext, motivo_de_rechazo).

    - tipo_canonico es None y motivo tiene detalle si no se pudo resolver.
    """
    m = NOMBRE_RE.match(nombre)
    if not m:
        return None, None, 0, "", "Nombre no cumple el formato `<Tipo> AAAA-MM-DD[ vN].(xls|xlsx)`"

    prefijo = m.group("tipo").strip()
    if prefijo in IGNORAR_PREFIJOS:
        return None, None, 0, m.group("ext").lower(), "Prefijo ignorado por diseño (ver CLAUDE.md §3)"

    tipo = _TIPOS_CI.get(prefijo.lower())
    if not tipo:
        return None, None, 0, m.group("ext").lower(), f"Prefijo desconocido: {prefijo!r}"

    try:
        fecha = dt.date.fromisoformat(m.group("fecha"))
    except ValueError:
        return None, None, 0, m.group("ext").lower(), f"Fecha inválida: {m.group('fecha')!r}"

    version = int(m.group("version")) if m.group("version") else 1
    return tipo, fecha, version, m.group("ext").lower(), None


def _hashes_cargados(conn: sqlite3.Connection) -> set[tuple[str, str]]:
    """Set de (hash, tipo) ya ingestados en esta PC."""
    rows = conn.execute(
        "SELECT hash_sha256, tipo FROM carga WHERE estado IN ('ok', 'parcial', 'ignorado');"
    ).fetchall()
    return {(r["hash_sha256"], r["tipo"]) for r in rows}


def _elegir_ganadora_por_version(candidatas: list[Tarea]) -> Tarea:
    """De varias Tareas con el mismo (tipo, fecha), devuelve la de mayor version.
    Empate (raro): la de nombre mayor (los `vN` ya ordenan)."""
    return max(candidatas, key=lambda t: (t.version, t.nombre))


# ---------------------------------------------------------------------------
# API principal
# ---------------------------------------------------------------------------


def detectar(
    entrada: Path | None = None,
    db_path: Path | None = None,
) -> DeteccionResultado:
    """Explora `entrada` (default: `settings.entrada`) y clasifica los archivos.

    - Los `.xls`/`.xlsx` con nombre válido y hash no visto antes → `tareas`.
    - Los que no matchean el regex o tienen prefijo desconocido → `rechazos`.
    - Los ya procesados por esta PC o pisados por otra versión → `ignorados`.
    """
    entrada = entrada or settings.entrada
    if not entrada or not entrada.exists():
        return DeteccionResultado(tareas=[], rechazos=[], ignorados=[])

    from pmc import db as db_mod
    conn = db_mod.connect(db_path)
    try:
        ya_cargados = _hashes_cargados(conn)

        tareas_crudas: list[Tarea] = []
        rechazos: list[Rechazo] = []
        ignorados: list[Path] = []

        for path in sorted(entrada.iterdir()):
            if not path.is_file():
                continue
            if path.suffix.lower() not in (".xls", ".xlsx"):
                continue
            tipo, fecha, version, _ext, motivo = parse_nombre(path.name)
            if motivo:
                # Prefijo ignorado por diseño: no es rechazo, es silencioso.
                if "Prefijo ignorado" in motivo:
                    ignorados.append(path)
                    continue
                rechazos.append(Rechazo(path=path, nombre=path.name, motivo=motivo))
                continue
            assert tipo and fecha
            h = hash_sha256(path)
            if (h, tipo) in ya_cargados:
                ignorados.append(path)
                continue
            tareas_crudas.append(Tarea(
                path=path, tipo=tipo, fecha_corte=fecha,
                version=version, hash_sha256=h, nombre=path.name,
            ))

        # Deduplicar por (tipo, fecha): gana la mayor versión.
        por_clave: dict[tuple[str, dt.date], list[Tarea]] = {}
        for t in tareas_crudas:
            por_clave.setdefault((t.tipo, t.fecha_corte), []).append(t)

        tareas: list[Tarea] = []
        for clave, candidatas in por_clave.items():
            if len(candidatas) == 1:
                tareas.append(candidatas[0])
                continue
            ganadora = _elegir_ganadora_por_version(candidatas)
            tareas.append(ganadora)
            for t in candidatas:
                if t is not ganadora:
                    ignorados.append(t.path)

        tareas.sort(key=lambda t: (ORDEN_TIPOS.get(t.tipo, 99), t.fecha_corte, t.nombre))
        return DeteccionResultado(tareas=tareas, rechazos=rechazos, ignorados=ignorados)
    finally:
        conn.close()


def main() -> int:
    """CLI de diagnóstico: imprime qué se detectó en la carpeta."""
    import argparse
    ap = argparse.ArgumentParser(description="Detector de archivos PMC.")
    ap.add_argument("--entrada", type=Path, default=None,
                    help="Override de PMC/Entrada; default = ONEDRIVE_PMC/Entrada")
    args = ap.parse_args()

    res = detectar(args.entrada)
    print(f"Tareas a procesar: {len(res.tareas)}")
    for t in res.tareas:
        v = f" v{t.version}" if t.version > 1 else ""
        print(f"  {t.tipo:16s} {t.fecha_corte}{v}  {t.nombre}")
    if res.rechazos:
        print(f"\nRechazos: {len(res.rechazos)}")
        for r in res.rechazos:
            print(f"  {r.nombre}: {r.motivo}")
    if res.ignorados:
        print(f"\nIgnorados: {len(res.ignorados)} (ya procesados o versión vieja)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
