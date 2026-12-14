"""Pantalla Corridas — lanzar el motor, ver historial, marcar referencia, comparar."""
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
from pmc.pipeline.correr_pmc import correr as correr_pmc

setup_pagina("Corridas", "🎯")
asegurar_migraciones()

st.title("Corridas")
st.caption("Cada corrida guarda su resultado y se puede marcar como Referencia para compararla.")

conn = conexion()


# ===========================================================================
# Lanzar corrida
# ===========================================================================
st.subheader("Correr PMC")
with st.form("run_form"):
    c1, c2 = st.columns(2)
    with c1:
        mes_pmc_override = st.text_input(
            "Mes PMC (override, serial Excel)",
            placeholder="dejar vacío = usar `param.Mes PMC`",
            key="run_mes",
        )
    with c2:
        corte_override = st.text_input(
            "Corte de stock (override, serial Excel)",
            placeholder="dejar vacío = usar `param.Corte de stock`",
            key="run_corte",
        )
    submit = st.form_submit_button("🚀 Correr PMC", type="primary", use_container_width=True)
    if submit:
        try:
            mes = int(mes_pmc_override) if mes_pmc_override.strip() else None
            corte = int(corte_override) if corte_override.strip() else None
        except ValueError:
            st.error("Los overrides deben ser números enteros (serial Excel).")
            mes = corte = None
            submit = False

        if submit:
            with st.spinner("Corriendo motor..."):
                try:
                    r = correr_pmc(mes_pmc=mes, corte=corte, guardar_db=True)
                    st.success(
                        f"Corrida OK #{r['corrida_id']}. "
                        f"Bloques: {sum(r['bloques'].values())} filas."
                    )
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(f"La corrida falló: {e}")


st.divider()

# ===========================================================================
# Listado + marcar referencia
# ===========================================================================
st.subheader("Historial")
filas = consultas.corridas_lista(conn)

if not filas:
    st.info("Todavía no hay corridas. Tocá **Correr PMC** arriba.")
else:
    df = pd.DataFrame(filas)
    df_show = df[[
        "id", "mes_pmc", "fecha_corte", "inicio", "fin", "estado",
        "lineas_pmc", "es_referencia", "nota",
    ]].rename(columns={
        "id": "ID", "mes_pmc": "Mes PMC", "fecha_corte": "Corte",
        "inicio": "Inicio", "fin": "Fin", "estado": "Estado",
        "lineas_pmc": "Líneas PMC", "es_referencia": "Referencia",
        "nota": "Nota",
    })
    st.dataframe(df_show, hide_index=True, use_container_width=True, height=400)

    # Toggle de referencia para una corrida concreta
    with st.expander("Marcar / desmarcar como Referencia"):
        ids = df["id"].tolist()
        c1, c2 = st.columns([2, 1])
        with c1:
            id_sel = st.selectbox("Corrida", ids, key="ref_id",
                                    format_func=lambda i: f"#{i} (mes {df[df['id']==i]['mes_pmc'].iloc[0]})")
        with c2:
            actual = int(df[df["id"] == id_sel]["es_referencia"].iloc[0])
            nuevo = st.checkbox("Es referencia", value=bool(actual), key="ref_flag")
        if st.button("Guardar flag Referencia", key="ref_save"):
            consultas.marcar_referencia(conn, int(id_sel), bool(nuevo))
            st.success(f"Corrida #{id_sel} {'marcada como' if nuevo else 'des-marcada de'} Referencia.")
            st.rerun()

    st.divider()

    # ===========================================================================
    # Comparación
    # ===========================================================================
    st.subheader("Comparar dos corridas")
    if len(filas) < 2:
        st.info("Necesitás al menos 2 corridas para comparar.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            id_a = st.selectbox("Corrida A (base)", ids, index=min(1, len(ids) - 1),
                                 key="cmp_a",
                                 format_func=lambda i: f"#{i} (mes {df[df['id']==i]['mes_pmc'].iloc[0]})")
        with c2:
            id_b = st.selectbox("Corrida B (contra)", ids, index=0,
                                 key="cmp_b",
                                 format_func=lambda i: f"#{i} (mes {df[df['id']==i]['mes_pmc'].iloc[0]})")

        if id_a != id_b:
            comp = consultas.comparar_corridas(conn, int(id_a), int(id_b))
            a, b = comp["a"], comp["b"]
            tcols = st.columns(3)
            with tcols[0]:
                st.metric(
                    f"Monto $ — #{b['id']} vs #{a['id']}",
                    f"${b['monto']:,.0f}",
                    f"{comp['delta_monto']:+,.0f}",
                )
            with tcols[1]:
                st.metric(
                    f"Unidades — #{b['id']} vs #{a['id']}",
                    f"{b['unidades']:,}",
                    f"{comp['delta_unidades']:+,}",
                )
            with tcols[2]:
                st.metric(
                    f"Líneas PMC — #{b['id']} vs #{a['id']}",
                    f"{b['lineas']:,}",
                    f"{comp['delta_lineas']:+,}",
                )
            st.caption(f"Base (A): #{a['id']} - ${a['monto']:,.0f} · {a['unidades']:,} u · "
                       f"{a['lineas']:,} líneas")
        else:
            st.info("Elegí dos corridas distintas.")
