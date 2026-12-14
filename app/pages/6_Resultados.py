"""Pantalla Resultados — tablas de cada bloque de la corrida elegida."""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import pandas as pd
import streamlit as st

from componentes import asegurar_migraciones, conexion, setup_pagina
from pmc.app import consultas
from pmc.app.bloques import BLOQUES, ORDEN_BLOQUES

setup_pagina("Resultados", "📊")
asegurar_migraciones()

st.title("Resultados")
st.caption("Elegí una corrida y explorá bloque por bloque con filtros.")

conn = conexion()
corridas = consultas.corridas_lista(conn)

if not corridas:
    st.info("Todavía no hay corridas guardadas. Andá a **Corridas** y lanzá la primera.")
    st.stop()

# Selector de corrida
ids = [c["id"] for c in corridas]
id_sel = st.selectbox(
    "Corrida",
    ids,
    format_func=lambda i: f"#{i} · mes {next(c['mes_pmc'] for c in corridas if c['id']==i)} · "
                           f"{'⭐ ref · ' if next(c['es_referencia'] for c in corridas if c['id']==i) else ''}"
                           f"{next(c['nota'] or '-' for c in corridas if c['id']==i)}",
    key="res_corr",
)

# Resumen rápido de la corrida
tot = consultas.totales_corrida(conn, int(id_sel))
cols = st.columns(3)
cols[0].metric("Líneas PMC", f"{tot['lineas']:,}")
cols[1].metric("Monto total ($ a costo)", f"${tot['monto']:,.0f}")
cols[2].metric("Unidades totales", f"{tot['unidades']:,}")

st.divider()

disponibles = consultas.bloques_disponibles(conn, int(id_sel))
# Solo mostramos bloques con al menos 1 fila (o siempre los principales)
mostrables = [b for b in ORDEN_BLOQUES if disponibles.get(b, 0) > 0]
if not mostrables:
    st.warning("La corrida no tiene bloques guardados.")
    st.stop()

tabs = st.tabs([f"{b} ({disponibles[b]})" for b in mostrables])

for tab, bloque in zip(tabs, mostrables):
    with tab:
        headers = BLOQUES.get(bloque, [])
        filas = consultas.bloque_corrida(conn, int(id_sel), bloque, limite=20_000)
        if not filas:
            st.info(f"Bloque {bloque} vacío.")
            continue
        # Padding a la cantidad de headers
        n = len(headers) if headers else max(len(f) for f in filas)
        filas_pad = [list(f) + [None] * (n - len(f)) for f in filas]
        cols_ = headers if headers else [f"col_{i}" for i in range(n)]
        df = pd.DataFrame(filas_pad, columns=cols_[:n])

        # Filtros rápidos en las primeras columnas string con <= 20 valores únicos
        aplicables = []
        for c in df.columns[:5]:
            if df[c].dtype == object:
                uniq = df[c].dropna().unique()
                if 2 <= len(uniq) <= 20:
                    aplicables.append(c)
        if aplicables:
            fcols = st.columns(len(aplicables))
            for col_f, nombre in zip(fcols, aplicables):
                with col_f:
                    sel = st.multiselect(nombre, sorted(df[nombre].dropna().unique().tolist()),
                                          default=[], key=f"filt_{bloque}_{nombre}")
                    if sel:
                        df = df[df[nombre].isin(sel)]

        st.caption(f"{len(df)} filas")
        st.dataframe(df, hide_index=True, use_container_width=True, height=500)

        st.download_button(
            "⬇️ Descargar CSV",
            df.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"corrida_{id_sel}_{bloque}.csv",
            mime="text/csv",
            key=f"dl_{bloque}",
        )
