"""Pantalla Parámetros — ABM de las tablas compartidas entre equipos.

Cada cambio genera un evento JSON en `PMC/Config/cambios/` y se aplica localmente
al instante. Las otras PCs lo ven cuando corran su ingest.
"""
from __future__ import annotations

import json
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

setup_pagina("Parámetros", "⚙️")
asegurar_migraciones()

st.title("Parámetros")
st.caption("Edición compartida con los otros equipos vía `PMC/Config/cambios/`. "
           f"Usuario actual: **{usuario_actual()}**.")

conn = conexion()


def _toast(resultado, accion: str) -> None:
    if resultado.motivo_rechazo:
        st.error(f"{accion.capitalize()} falló: {resultado.motivo_rechazo}")
    else:
        msg = f"{accion.capitalize()} aplicada."
        if resultado.archivo:
            msg += f" Archivo: `{resultado.archivo.name}`."
        if resultado.advertencia:
            st.warning(resultado.advertencia)
        st.success(msg)


tabs = st.tabs([
    "Cobertura",
    "Proveedores",
    "Presupuesto",
    "Esenciales",
    "FMG mínimos (SKU)",
    "Marcas sin reposición",
])

# ---------------------------------------------------------------------------
# COBERTURA
# ---------------------------------------------------------------------------
with tabs[0]:
    st.markdown("**Meses de cobertura por rubro × proveedor** (override de `meses_cobertura`).")
    filas = consultas.cobertura_lista(conn)
    if filas:
        df = pd.DataFrame(filas).rename(columns={
            "rubro_codigo": "Rubro", "proveedor_codigo": "Proveedor", "meses": "Meses",
        })
        st.dataframe(df, hide_index=True, use_container_width=True, height=350)
    else:
        st.info("Sin overrides de cobertura cargados.")

    st.divider()
    with st.form("cobertura_form"):
        st.markdown("**Agregar / modificar**")
        c1, c2, c3 = st.columns(3)
        with c1:
            rubro = st.selectbox("Rubro", consultas.rubros_codigos(conn), key="cob_rubro")
        with c2:
            prov = st.selectbox("Proveedor", consultas.proveedores_codigos(conn), key="cob_prov")
        with c3:
            meses = st.number_input("Meses", min_value=0.0, max_value=24.0,
                                     value=2.0, step=0.5, key="cob_meses")
        colA, colB = st.columns(2)
        with colA:
            submit = st.form_submit_button("Guardar", type="primary", use_container_width=True)
        with colB:
            eliminar = st.form_submit_button("Eliminar", use_container_width=True)
        if submit:
            r = escribir_evento(
                "cobertura_rubro_prov", "modificacion",
                {"rubro_codigo": rubro, "proveedor_codigo": prov},
                {"meses": float(meses)},
            )
            _toast(r, "modificación")
            st.rerun()
        elif eliminar:
            r = escribir_evento(
                "cobertura_rubro_prov", "baja",
                {"rubro_codigo": rubro, "proveedor_codigo": prov},
                {},
            )
            _toast(r, "baja")
            st.rerun()


# ---------------------------------------------------------------------------
# PROVEEDORES — plazos y pago
# ---------------------------------------------------------------------------
with tabs[1]:
    st.markdown("**Plazos (en días hábiles) y forma de pago por proveedor.** "
                "Al armar la entrada del motor se convierten a corridos con `ceil(h × 7 / 5)`.")
    filas = consultas.proveedores_lista(conn)
    df = pd.DataFrame(filas).rename(columns={
        "proveedor": "Proveedor",
        "plazo_dias": "Plazo (corridos, legacy)",
        "verificacion_dias": "Verif (corridos, legacy)",
        "plazo_habiles": "Plazo (hábiles)",
        "verificacion_habiles": "Verif (hábiles)",
        "pago_terms": "Pago",
        "pago_metodo": "Método",
        "override_app": "Override app",
    })
    # Filtro de búsqueda
    busca = st.text_input("Buscar proveedor", key="prov_busca")
    if busca:
        df = df[df["Proveedor"].str.contains(busca, case=False, na=False)]
    st.caption(f"{len(df)} proveedores")
    st.dataframe(df, hide_index=True, use_container_width=True, height=400)

    st.divider()
    with st.form("prov_form"):
        st.markdown("**Agregar / modificar**")
        c1, c2 = st.columns(2)
        with c1:
            prov_sel = st.selectbox("Proveedor", consultas.proveedores_codigos(conn), key="prov_sel")
        with c2:
            override = st.checkbox("Marcar como override_app", value=True, key="prov_override",
                                   help="Si está marcado, el valor manda sobre el histórico del kit.")

        c3, c4, c5, c6 = st.columns(4)
        with c3:
            plazo_h = st.number_input("Plazo (hábiles)", min_value=0.0, value=5.0,
                                       step=0.5, key="prov_ph")
        with c4:
            verif_h = st.number_input("Verif. (hábiles)", min_value=0.0, value=2.0,
                                       step=0.5, key="prov_vh")
        with c5:
            terms = st.text_input("Pago (terms)", key="prov_terms",
                                   placeholder="NET30 / 15-30 / …")
        with c6:
            metodo = st.text_input("Método", key="prov_metodo",
                                    placeholder="TRF / CHQ / …")
        submit = st.form_submit_button("Guardar", type="primary", use_container_width=True)
        if submit:
            r = escribir_evento(
                "param_proveedor_cond", "modificacion",
                {"proveedor_codigo": prov_sel},
                {
                    "plazo_habiles": float(plazo_h),
                    "verificacion_habiles": float(verif_h),
                    "pago_terms": terms or None,
                    "pago_metodo": metodo or None,
                },
            )
            _toast(r, "modificación")
            st.rerun()


# ---------------------------------------------------------------------------
# PRESUPUESTO
# ---------------------------------------------------------------------------
with tabs[2]:
    st.markdown("**Tope mensual por rubro.** Administración lo informa; el motor lo usa para `AjustePMC`.")
    filas = consultas.presupuesto_lista(conn)
    if filas:
        df = pd.DataFrame(filas).rename(columns={
            "mes": "Mes (AAAAMM)", "rubro_codigo": "Rubro",
            "monto": "Monto a costo", "estado": "Estado",
        })
        st.dataframe(df, hide_index=True, use_container_width=True, height=300)
    else:
        st.info("Sin presupuesto cargado.")

    st.divider()
    with st.form("pres_form"):
        st.markdown("**Agregar / modificar**")
        c1, c2, c3 = st.columns(3)
        with c1:
            mes = st.number_input("Mes (AAAAMM)", min_value=200001, max_value=209912,
                                   value=202701, step=1, key="pres_mes")
        with c2:
            rubro = st.selectbox("Rubro", consultas.rubros_codigos(conn), key="pres_rubro")
        with c3:
            monto = st.number_input("Monto a costo", min_value=0.0, value=0.0,
                                     step=1000.0, format="%.2f", key="pres_monto")
        c4, c5 = st.columns(2)
        with c4:
            submit = st.form_submit_button("Guardar", type="primary", use_container_width=True)
        with c5:
            eliminar = st.form_submit_button("Eliminar", use_container_width=True)
        if submit:
            r = escribir_evento(
                "presupuesto", "modificacion",
                {"mes": int(mes), "rubro_codigo": rubro},
                {"monto": float(monto), "estado": "CARGADO"},
            )
            _toast(r, "modificación")
            st.rerun()
        elif eliminar:
            r = escribir_evento(
                "presupuesto", "baja",
                {"mes": int(mes), "rubro_codigo": rubro}, {},
            )
            _toast(r, "baja")
            st.rerun()


# ---------------------------------------------------------------------------
# ESENCIALES
# ---------------------------------------------------------------------------
with tabs[3]:
    st.markdown("**SKU esenciales por local con mínimo de góndola.**")
    filas = consultas.esenciales_lista(conn)
    if filas:
        df = pd.DataFrame(filas).rename(columns={
            "sku": "SKU", "local_codigo": "Local", "minimo": "Mínimo",
            "desde": "Desde", "hasta": "Hasta",
        })
        st.dataframe(df, hide_index=True, use_container_width=True, height=300)
    else:
        st.info("Sin esenciales cargados.")

    st.divider()
    with st.form("esenc_form"):
        st.markdown("**Agregar / modificar**")
        c1, c2, c3 = st.columns(3)
        with c1:
            sku = st.text_input("SKU", key="esenc_sku")
        with c2:
            local = st.selectbox("Local", consultas.locales_codigos(conn), key="esenc_local")
        with c3:
            minimo = st.number_input("Mínimo", min_value=0.0, value=1.0, step=1.0, key="esenc_min")
        c4, c5 = st.columns(2)
        with c4:
            submit = st.form_submit_button("Guardar", type="primary", use_container_width=True,
                                            disabled=not sku)
        with c5:
            eliminar = st.form_submit_button("Eliminar", use_container_width=True, disabled=not sku)
        if submit and sku:
            r = escribir_evento(
                "esenciales", "modificacion",
                {"sku": sku, "local_codigo": local},
                {"minimo": float(minimo)},
            )
            _toast(r, "modificación")
            st.rerun()
        elif eliminar and sku:
            r = escribir_evento(
                "esenciales", "baja",
                {"sku": sku, "local_codigo": local}, {},
            )
            _toast(r, "baja")
            st.rerun()


# ---------------------------------------------------------------------------
# FMG MÍNIMOS (SKU)
# ---------------------------------------------------------------------------
with tabs[4]:
    st.markdown("**Mínimo de góndola por SKU × local.** "
                "Se aplica sobre la última versión de FMG cargada. "
                "Si todavía no cargaste un archivo FMG, el formulario avisa.")
    with st.form("fmg_min_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            sku = st.text_input("SKU", key="fmg_min_sku")
        with c2:
            local = st.selectbox("Local", consultas.locales_codigos(conn), key="fmg_min_local")
        with c3:
            minimo = st.number_input("Mínimo", min_value=0.0, value=1.0, step=1.0, key="fmg_min_val")
        submit = st.form_submit_button("Guardar", type="primary", use_container_width=True,
                                        disabled=not sku)
        if submit and sku:
            r = escribir_evento(
                "fmg_minimo", "modificacion",
                {"sku": sku, "local_codigo": local},
                {"minimo": float(minimo)},
            )
            _toast(r, "modificación")
            st.rerun()


# ---------------------------------------------------------------------------
# MARCAS SIN REPOSICIÓN
# ---------------------------------------------------------------------------
with tabs[5]:
    st.markdown("**Marcas que el motor NO debe reponer.**")
    rows = conn.execute(
        "SELECT marca_codigo, activa FROM marcas_sin_reposicion ORDER BY activa DESC, marca_codigo;"
    ).fetchall()
    df = pd.DataFrame([dict(r) for r in rows]).rename(columns={
        "marca_codigo": "Marca", "activa": "Activa",
    })
    busca = st.text_input("Buscar marca", key="msr_busca")
    if busca and len(df):
        df = df[df["Marca"].str.contains(busca, case=False, na=False)]
    st.caption(f"{len(df)} marcas")
    st.dataframe(df, hide_index=True, use_container_width=True, height=300)

    st.divider()
    with st.form("msr_form"):
        marcas_todas = [r["codigo"] for r in conn.execute(
            "SELECT codigo FROM marca ORDER BY codigo;"
        )]
        c1, c2 = st.columns([2, 1])
        with c1:
            marca = st.selectbox("Marca", marcas_todas, key="msr_marca")
        with c2:
            activa = st.checkbox("Activa (sin reposición)", value=True, key="msr_activa")
        submit = st.form_submit_button("Guardar", type="primary", use_container_width=True)
        if submit:
            r = escribir_evento(
                "marcas_sin_reposicion", "modificacion",
                {"marca_codigo": marca},
                {"activa": bool(activa)},
            )
            _toast(r, "modificación")
            st.rerun()
