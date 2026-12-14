"""Pantalla Cargas — ingesta de archivos de `PMC/Entrada` y revisión de estado."""
from __future__ import annotations

import sys
from pathlib import Path

# bootstrap sys.path para que `componentes` importe aunque Streamlit ejecute desde subcarpeta
_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import pandas as pd
import streamlit as st

from componentes import (
    asegurar_migraciones,
    conexion,
    setup_pagina,
)
from pmc.app.consultas import listado_cargas
from pmc.config import settings
from pmc.ingest import ingestor

setup_pagina("Cargas", "📥")
asegurar_migraciones()

st.title("Cargas")
st.caption("Archivos procesados por **esta PC**. Las otras PCs los procesan al abrir su app.")

# --- Acción: actualizar --------------------------------------------------
cols = st.columns([1, 3])
with cols[0]:
    disable = settings.entrada is None
    if st.button("🔄 Actualizar", type="primary", disabled=disable, use_container_width=True):
        with st.spinner("Procesando archivos nuevos..."):
            resumen = ingestor.actualizar()
        st.success(
            f"Procesados: {len(resumen.procesados)} · "
            f"Rechazados por nombre: {len(resumen.rechazados)} · "
            f"Eventos aplicados: {resumen.eventos_aplicados}"
        )
        # Detalles del resumen
        if resumen.rechazados:
            with st.expander(f"Rechazados por nombre ({len(resumen.rechazados)})"):
                st.table(pd.DataFrame(resumen.rechazados))
        if resumen.eventos_rechazados:
            with st.expander(f"Eventos rechazados ({len(resumen.eventos_rechazados)})"):
                st.table(pd.DataFrame(resumen.eventos_rechazados, columns=["archivo", "motivo"]))
        if any(p.estado == "error" for p in resumen.procesados):
            errs = [p for p in resumen.procesados if p.estado == "error"]
            with st.expander(f"Archivos con error ({len(errs)})"):
                for e in errs:
                    st.write(f"**{e.archivo}** — {e.motivo}")
with cols[1]:
    if settings.entrada:
        st.caption(f"Carpeta: `{settings.entrada}`")
    else:
        st.warning("Configurá `ONEDRIVE_PMC` en `.env` para que la app sepa dónde está PMC/Entrada.")

st.divider()

# --- Historial de cargas -------------------------------------------------
st.subheader("Historial")

conn = conexion()
cargas = listado_cargas(conn, limite=500)

if not cargas:
    st.info("Todavía no hay cargas registradas en esta PC.")
else:
    df = pd.DataFrame(cargas)[[
        "ts_ejecucion", "tipo", "archivo_nombre", "fecha_corte_iso",
        "estado", "filas_ok", "filas_rechazo", "mensaje",
    ]].rename(columns={
        "ts_ejecucion": "Procesado",
        "tipo": "Tipo",
        "archivo_nombre": "Archivo",
        "fecha_corte_iso": "Fecha corte",
        "estado": "Estado",
        "filas_ok": "Filas OK",
        "filas_rechazo": "Filas rech.",
        "mensaje": "Mensaje",
    })

    # Filtros
    fcols = st.columns(3)
    with fcols[0]:
        tipos = ["(todos)"] + sorted(df["Tipo"].unique().tolist())
        sel_tipo = st.selectbox("Tipo", tipos, key="carga_tipo")
    with fcols[1]:
        estados = ["(todos)"] + sorted(df["Estado"].unique().tolist())
        sel_estado = st.selectbox("Estado", estados, key="carga_estado")
    with fcols[2]:
        busca = st.text_input("Buscar en archivo", key="carga_busca")

    filtrado = df.copy()
    if sel_tipo != "(todos)":
        filtrado = filtrado[filtrado["Tipo"] == sel_tipo]
    if sel_estado != "(todos)":
        filtrado = filtrado[filtrado["Estado"] == sel_estado]
    if busca:
        filtrado = filtrado[filtrado["Archivo"].str.contains(busca, case=False, na=False)]

    st.caption(f"{len(filtrado)} de {len(df)} filas")
    st.dataframe(filtrado, hide_index=True, use_container_width=True, height=500)

    # Descarga CSV
    st.download_button(
        "⬇️ Descargar CSV",
        filtrado.to_csv(index=False).encode("utf-8-sig"),
        file_name="cargas.csv",
        mime="text/csv",
    )
