"""Conexión SQLite y migrador por archivos .sql.

Las migraciones son archivos `NNNN_nombre.sql` en `pmc/schema/`. Se aplican en orden
numérico y se registran en la tabla `schema_version`. Idempotente: una migración ya
aplicada no se vuelve a correr.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import settings

SCHEMA_DIR = Path(__file__).resolve().parent / "schema"
_NAME_RE = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$", re.IGNORECASE)


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _ensure_schema_version(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            version INTEGER PRIMARY KEY,
            nombre TEXT NOT NULL,
            aplicada_en TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )
    conn.commit()


def _aplicadas(conn: sqlite3.Connection) -> set[int]:
    rows = conn.execute("SELECT version FROM schema_version;").fetchall()
    return {r["version"] for r in rows}


def _migraciones_disponibles() -> list[tuple[int, str, Path]]:
    out: list[tuple[int, str, Path]] = []
    for path in sorted(SCHEMA_DIR.glob("*.sql")):
        m = _NAME_RE.match(path.name)
        if not m:
            continue
        out.append((int(m.group(1)), m.group(2), path))
    return out


def migrar(db_path: Path | None = None) -> list[int]:
    """Aplica las migraciones pendientes. Devuelve las versiones aplicadas ahora."""
    conn = connect(db_path)
    try:
        _ensure_schema_version(conn)
        ya = _aplicadas(conn)
        nuevas: list[int] = []
        for version, nombre, path in _migraciones_disponibles():
            if version in ya:
                continue
            sql = path.read_text(encoding="utf-8")
            with transaction(conn):
                conn.executescript(sql)
                conn.execute(
                    "INSERT INTO schema_version (version, nombre) VALUES (?, ?);",
                    (version, nombre),
                )
            nuevas.append(version)
        return nuevas
    finally:
        conn.close()


if __name__ == "__main__":
    aplicadas = migrar()
    if aplicadas:
        print(f"Migraciones aplicadas: {aplicadas}")
    else:
        print("Base al día, no hay migraciones pendientes.")
