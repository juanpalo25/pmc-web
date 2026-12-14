"""Helpers UI compartidos entre páginas Streamlit."""
from __future__ import annotations

import datetime as dt
import os
import sqlite3
import sys
from pathlib import Path

# La app se corre con `streamlit run app/Inicio.py` desde la raíz del repo.
# Agregamos la raíz al sys.path para importar `pmc.*`.
REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import streamlit as st  # noqa: E402

from pmc import db  # noqa: E402
from pmc.config import settings  # noqa: E402


def setup_pagina(titulo: str, icono: str = "📊") -> None:
    """Config base para cada página."""
    st.set_page_config(page_title=f"PMC — {titulo}", page_icon=icono, layout="wide")
    _sidebar()


def _sidebar() -> None:
    with st.sidebar:
        st.caption("PMC Web")
        st.write(f"**Usuario:** `{usuario_actual()}`")
        if settings.onedrive_pmc:
            st.write(f"**Carpeta:** `{settings.onedrive_pmc}`")
        else:
            st.warning("ONEDRIVE_PMC no configurado en .env")
        st.caption(f"DB: `{settings.db_path.name}`")
        st.caption(f"Última apertura: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}")


def usuario_actual() -> str:
    try:
        return os.getlogin()
    except OSError:
        return os.environ.get("USERNAME") or os.environ.get("USER") or "desconocido"


@st.cache_resource
def conexion() -> sqlite3.Connection:
    """Conexión SQLite cacheada por la sesión Streamlit.

    Streamlit re-ejecuta el script en cada interacción; con cache_resource reusamos
    la misma conexión. Se marca `check_same_thread=False` porque Streamlit sirve en
    un thread distinto al del REPL.
    """
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def asegurar_migraciones() -> None:
    """Corre migraciones pendientes al abrir la app (idempotente)."""
    try:
        db.migrar()
    except Exception as e:  # noqa: BLE001
        st.error(f"No se pudieron aplicar migraciones: {e}")


def tarjetas_kpi(items: list[tuple[str, int | str, str | None]]) -> None:
    """Pinta una fila de métricas. items = [(label, value, delta_or_hint), ...]."""
    cols = st.columns(len(items))
    for col, (label, value, hint) in zip(cols, items):
        with col:
            st.metric(label, value, hint)


def badge(texto: str, color: str = "gray") -> str:
    """HTML inline simple para destacar un estado (usar con st.markdown)."""
    colores = {
        "ok": "#1f9d55", "error": "#d64545", "ignorado": "#a0a0a0",
        "parcial": "#e0a400", "gray": "#6b7280", "info": "#3b82f6",
    }
    c = colores.get(color, "#6b7280")
    return (f"<span style='background:{c};color:white;padding:2px 8px;"
            f"border-radius:4px;font-size:0.8em;'>{texto}</span>")
