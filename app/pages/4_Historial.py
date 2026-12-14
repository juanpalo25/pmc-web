"""Pantalla Historial — quién tocó qué, cuándo. Lee `cambio_log`."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import pandas as pd
import streamlit as st

from componentes import asegurar_migraciones, conexion, setup_pagina
from pmc.app import consultas

setup_pagina("Historial", "📜")
asegurar_migraciones()

st.title("Historial de cambios")
st.caption("Cada cambio de parámetros/listas. Se registra el usuario, la tabla y el valor. "
           "Los archivos reales viven en `PMC/Config/cambios/`.")

conn = conexion()

# --- Filtros ----------------------------------------------------------------
usuarios = [r["usuario"] for r in conn.execute(
    "SELECT DISTINCT usuario FROM cambio_log ORDER BY usuario;"
).fetchall()]
tablas = [r["tabla"] for r in conn.execute(
    "SELECT DISTINCT tabla FROM cambio_log ORDER BY tabla;"
).fetchall()]

c1, c2, c3 = st.columns(3)
with c1:
    usuario = st.selectbox("Usuario", ["(todos)"] + usuarios, key="hist_usuario")
with c2:
    tabla = st.selectbox("Tabla", ["(todas)"] + tablas, key="hist_tabla")
with c3:
    limite = st.number_input("Filas máx.", min_value=50, max_value=5000, value=500, step=50)

filas = consultas.cambio_log(
    conn,
    usuario=None if usuario == "(todos)" else usuario,
    tabla=None if tabla == "(todas)" else tabla,
    limite=int(limite),
)

if not filas:
    st.info("Sin cambios registrados.")
else:
    # Decodificamos JSON de clave/valores para mostrar legible
    df = pd.DataFrame(filas)
    df["Clave"] = df["clave_json"].apply(
        lambda s: ", ".join(f"{k}={v}" for k, v in json.loads(s).items())
    )
    df["Valores"] = df["valores_json"].apply(
        lambda s: ", ".join(f"{k}={v}" for k, v in json.loads(s).items()) if json.loads(s) else "-"
    )
    df_show = df[[
        "ts_evento", "usuario", "tabla", "accion", "Clave", "Valores", "archivo",
    ]].rename(columns={
        "ts_evento": "Timestamp (UTC)",
        "usuario": "Usuario",
        "tabla": "Tabla",
        "accion": "Acción",
        "archivo": "Archivo",
    })
    st.caption(f"{len(df_show)} cambios")
    st.dataframe(df_show, hide_index=True, use_container_width=True, height=600)

    # Descarga CSV
    st.download_button(
        "⬇️ Descargar CSV",
        df_show.to_csv(index=False).encode("utf-8-sig"),
        file_name="historial.csv",
        mime="text/csv",
    )
