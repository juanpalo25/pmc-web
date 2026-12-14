"""Pantalla Export — descargar una corrida como `.xlsx` con las hojas del motor."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import streamlit as st

from componentes import asegurar_migraciones, conexion, setup_pagina
from pmc.app import consultas
from pmc.export import excel as excel_export

setup_pagina("Export", "⬇️")
asegurar_migraciones()

st.title("Export")
st.caption("Descargá los resultados de una corrida como `.xlsx` para abrir en Excel o "
           "compartirlo. Las hojas replican los bloques del motor.")

conn = conexion()
corridas = consultas.corridas_lista(conn)
if not corridas:
    st.info("Todavía no hay corridas guardadas.")
    st.stop()

ids = [c["id"] for c in corridas]
id_sel = st.selectbox(
    "Corrida",
    ids,
    format_func=lambda i: (f"#{i} · mes {next(c['mes_pmc'] for c in corridas if c['id']==i)} · "
                            f"{'⭐ ref · ' if next(c['es_referencia'] for c in corridas if c['id']==i) else ''}"
                            f"{next(c['nota'] or '-' for c in corridas if c['id']==i)}"),
    key="exp_corr",
)

tot = consultas.totales_corrida(conn, int(id_sel))
cols = st.columns(3)
cols[0].metric("Líneas PMC", f"{tot['lineas']:,}")
cols[1].metric("Monto total $", f"${tot['monto']:,.0f}")
cols[2].metric("Unidades totales", f"{tot['unidades']:,}")

st.divider()

if st.button("🧮 Generar .xlsx", type="primary"):
    with st.spinner("Armando archivo..."):
        data = excel_export.exportar_corrida(conn, int(id_sel))
    nombre = f"pmc_corrida_{id_sel}_{dt.datetime.now():%Y%m%d-%H%M%S}.xlsx"
    st.download_button(
        "⬇️ Descargar",
        data,
        file_name=nombre,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )
    st.success(f"Archivo listo: {nombre}")
