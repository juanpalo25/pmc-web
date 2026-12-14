"""Pantalla Familias FMG — asignación asistida de SKU a códigos X.

Flujo:
1. Elegí una familia de la lista (prioriza las que todavía no tienen SKU).
2. La app sugiere SKU candidatos matcheando marca + descripción contra el maestro.
3. Marcás los que querés asignar y hacés **Confirmar** → se crean eventos
   `fmg_familia_sku` alta (uno por SKU) que se replican a los otros equipos.
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import pandas as pd
import streamlit as st

from componentes import asegurar_migraciones, conexion, setup_pagina, usuario_actual
from pmc.app import consultas
from pmc.params.eventos_writer import escribir_evento

setup_pagina("Familias FMG", "🧩")
asegurar_migraciones()

st.title("Familias FMG")
st.caption("Asignación de SKU a familias de códigos X. "
           "Cada confirmación genera un evento `fmg_familia_sku` por SKU.")

conn = conexion()

familias = consultas.familias_pendientes(conn)
if not familias:
    st.info("Todavía no se cargó un archivo `FMG` con familias X. "
             "Subilo a `PMC/Entrada` y tocá **Actualizar** en Cargas.")
    st.stop()

# --- Lista de familias --------------------------------------------------
st.subheader("Familias detectadas")
df_fam = pd.DataFrame(familias).rename(columns={
    "local_codigo": "Local", "familia": "Familia", "minimo": "Mínimo",
    "descripcion_generica": "Descripción", "sku_asignados": "SKU asignados",
})
st.dataframe(df_fam, hide_index=True, use_container_width=True, height=250)

st.divider()

# --- Trabajar una familia -----------------------------------------------
st.subheader("Asignar SKU a una familia")
opciones = [(f["local_codigo"], f["familia"]) for f in familias]

c1, c2 = st.columns([2, 1])
with c1:
    sel = st.selectbox(
        "Familia × Local",
        opciones,
        format_func=lambda x: f"{x[0]} · {x[1]}",
        key="fam_sel",
    )
with c2:
    limite = st.number_input("Candidatos a mostrar", 5, 100, value=30, step=5)

if sel is None:
    st.stop()

local_sel, familia_sel = sel
f_actual = next(f for f in familias if f["local_codigo"] == local_sel and f["familia"] == familia_sel)
descripcion = f_actual["descripcion_generica"] or familia_sel
st.caption(f"Mínimo: **{f_actual['minimo']}** · SKU asignados: **{f_actual['sku_asignados']}**")

# Sugerencias
sugs = consultas.sugerir_sku_para_familia(conn, familia_sel, descripcion, limite=int(limite))
if not sugs:
    st.warning("No encontré SKU candidatos con la heurística (marca + tokens de la descripción). "
                "Probá editar manualmente en **Parámetros → FMG mínimos (SKU)**.")
    st.stop()

st.subheader(f"Candidatos ({len(sugs)})")
st.caption(
    "**Score:** marca match = 3 · descripción match = 1. "
    "Los SKU marcados como *ya asignado* salen primero."
)

df_sug = pd.DataFrame(sugs).rename(columns={
    "sku": "SKU", "descripcion": "Descripción", "marca": "Marca",
    "proveedor": "Proveedor", "rubro": "Rubro", "score": "Score",
    "tokens": "Tokens match", "ya_asignado": "Ya asignado",
})

# Checkbox por fila con st.data_editor
df_sug["Asignar"] = df_sug["Ya asignado"]
edit = st.data_editor(
    df_sug[["Asignar", "SKU", "Descripción", "Marca", "Score", "Tokens match", "Ya asignado"]],
    hide_index=True, use_container_width=True, height=400,
    column_config={
        "Asignar": st.column_config.CheckboxColumn(default=False),
        "Ya asignado": st.column_config.CheckboxColumn(disabled=True),
    },
    disabled=["SKU", "Descripción", "Marca", "Score", "Tokens match", "Ya asignado"],
    key=f"edit_{local_sel}_{familia_sel}",
)

cols = st.columns(2)
with cols[0]:
    if st.button("✅ Confirmar selección", type="primary", use_container_width=True):
        a_asignar = edit[(edit["Asignar"] == True) & (edit["Ya asignado"] == False)]
        if a_asignar.empty:
            st.info("No hay SKU nuevos para asignar en esta selección.")
        else:
            ok = fallas = 0
            for _, row in a_asignar.iterrows():
                r = escribir_evento(
                    "fmg_familia_sku", "alta",
                    {"familia": familia_sel, "sku": row["SKU"]},
                    {"confirmado_por": usuario_actual()},
                )
                if r.aplicado_local:
                    ok += 1
                else:
                    fallas += 1
            st.success(f"Confirmados {ok} SKU." + (f" {fallas} con error." if fallas else ""))
            st.rerun()
with cols[1]:
    quitar = edit[(edit["Asignar"] == False) & (edit["Ya asignado"] == True)]
    if not quitar.empty and st.button(f"🗑 Quitar {len(quitar)} asignaciones",
                                       use_container_width=True):
        ok = 0
        for _, row in quitar.iterrows():
            r = escribir_evento(
                "fmg_familia_sku", "baja",
                {"familia": familia_sel, "sku": row["SKU"]}, {},
            )
            if r.aplicado_local:
                ok += 1
        st.success(f"Quitadas {ok} asignaciones.")
        st.rerun()
