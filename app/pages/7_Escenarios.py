"""Pantalla Escenarios — correr el motor con overrides sin tocar la corrida oficial.

Overrides disponibles en Chunk C:
- **Meses de cobertura (total)**: reemplaza el valor en todos los rubros.
- **OC "confirmar": contar / no contar**: toggle para medir el impacto de las OC
  marcadas "Confirmar antes de contar" (que por regla C1 hoy se ignoran).

Después de correr, se muestra el delta vs una corrida de Referencia (si hay alguna).
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import streamlit as st

from componentes import asegurar_migraciones, conexion, setup_pagina
from pmc.app import consultas
from pmc.pipeline.correr_pmc import correr as correr_pmc

setup_pagina("Escenarios", "🎲")
asegurar_migraciones()

st.title("Escenarios")
st.caption("Corré el motor con parámetros alternativos. La corrida queda guardada con "
           "una nota descriptiva (no reemplaza a la oficial).")

conn = conexion()
corridas = consultas.corridas_lista(conn)
referencias = [c for c in corridas if c["es_referencia"]]

with st.form("escenario_form"):
    st.subheader("Parámetros del escenario")
    c1, c2 = st.columns(2)
    with c1:
        usar_cob = st.checkbox("Sobrescribir meses de cobertura (todos los rubros)",
                                value=False, key="esc_usar_cob")
        meses_cob = st.number_input(
            "Meses de cobertura", min_value=0.0, max_value=12.0,
            value=2.0, step=0.5, key="esc_cob", disabled=not usar_cob,
        )
    with c2:
        ignorar_conf = st.checkbox(
            "OC 'Confirmar': contar como no-confirmar",
            value=False, key="esc_ign_conf",
            help="El motor contará las OC con flag 'Confirmar' como si estuvieran listas.",
        )

    c3, c4 = st.columns(2)
    with c3:
        mes_pmc = st.text_input(
            "Mes PMC (override, serial Excel, opcional)", key="esc_mes",
        )
    with c4:
        corte = st.text_input(
            "Corte de stock (override, serial Excel, opcional)", key="esc_corte",
        )

    nota = st.text_input(
        "Nota (para identificar el escenario en el historial)",
        value="Escenario", key="esc_nota",
    )

    referencia_id = None
    if referencias:
        opciones = [c["id"] for c in referencias]
        referencia_id = st.selectbox(
            "Comparar contra corrida de Referencia",
            options=[None] + opciones,
            format_func=lambda x: "(sin comparación)" if x is None else f"#{x} · "
                                   f"mes {next(c['mes_pmc'] for c in referencias if c['id']==x)}",
            key="esc_ref",
        )
    else:
        st.info("No hay corridas marcadas como Referencia. Marcá alguna en **Corridas** "
                "para activar la comparación.")

    submit = st.form_submit_button("🚀 Correr escenario", type="primary", use_container_width=True)
    if submit:
        try:
            mes_int = int(mes_pmc) if mes_pmc.strip() else None
            corte_int = int(corte) if corte.strip() else None
        except ValueError:
            st.error("Los overrides Mes/Corte deben ser números enteros (serial Excel).")
            submit = False

        if submit:
            with st.spinner("Corriendo motor con el escenario..."):
                try:
                    r = correr_pmc(
                        mes_pmc=mes_int, corte=corte_int,
                        meses_cobertura_total=(float(meses_cob) if usar_cob else None),
                        ignorar_confirmar=bool(ignorar_conf),
                        nota=nota or "Escenario",
                    )
                    st.success(f"Escenario guardado como corrida #{r['corrida_id']}.")
                    st.session_state["esc_ultima"] = r["corrida_id"]
                    if referencia_id:
                        st.session_state["esc_ref"] = int(referencia_id)
                except Exception as e:  # noqa: BLE001
                    st.error(f"Escenario falló: {e}")

# --- Comparación ----------------------------------------------------------
st.divider()
st.subheader("Comparación con Referencia")
ultima = st.session_state.get("esc_ultima")
ref = st.session_state.get("esc_ref")
if ultima and ref:
    comp = consultas.comparar_corridas(conn, int(ref), int(ultima))
    a, b = comp["a"], comp["b"]
    tcols = st.columns(3)
    with tcols[0]:
        st.metric(f"Monto $ · #{b['id']} vs #{a['id']}",
                   f"${b['monto']:,.0f}", f"{comp['delta_monto']:+,.0f}")
    with tcols[1]:
        st.metric(f"Unidades · #{b['id']} vs #{a['id']}",
                   f"{b['unidades']:,}", f"{comp['delta_unidades']:+,}")
    with tcols[2]:
        st.metric(f"Líneas PMC · #{b['id']} vs #{a['id']}",
                   f"{b['lineas']:,}", f"{comp['delta_lineas']:+,}")
    st.caption(f"Referencia (A): #{a['id']} · ${a['monto']:,.0f} · {a['unidades']:,} u · "
               f"{a['lineas']:,} líneas")
elif ultima:
    st.caption(f"Última corrida de escenario: #{ultima}. Elegí una referencia arriba para comparar.")
else:
    st.info("Corré un escenario para ver la comparación acá.")
