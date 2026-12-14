"""Pantalla de inicio — resumen de estado del sistema.

Correr con: `streamlit run app/Inicio.py` desde la raíz del repo.
"""
from __future__ import annotations

import streamlit as st

from componentes import (
    asegurar_migraciones,
    conexion,
    setup_pagina,
    tarjetas_kpi,
)
from pmc.app.consultas import resumen_estado, resumen_calidad

setup_pagina("Inicio", "🏠")
asegurar_migraciones()

st.title("PMC — Resumen")
st.caption("Estado del sistema. Las pantallas de la izquierda tienen el detalle.")

conn = conexion()
estado = resumen_estado(conn)
calidad = resumen_calidad(conn)

# --- Fila 1: datos y corridas --------------------------------------------
st.subheader("Datos")
tarjetas_kpi([
    ("Cargas (total)", estado["cargas_total"], None),
    ("Cargas OK últimos 7 d", estado["cargas_ok_7d"], None),
    ("Cargas con error 7 d", estado["cargas_error_7d"],
     "revisar en Cargas" if estado["cargas_error_7d"] else None),
    ("Eventos de config aplicados", estado["eventos_aplicados"], None),
])

st.subheader("Corridas")
cols = st.columns([1, 3])
with cols[0]:
    st.metric("Corridas guardadas", estado["corridas_total"])
with cols[1]:
    ult = estado["ultima_corrida"]
    if ult:
        st.write(
            f"**Última corrida:** #{ult['id']} · mes PMC `{ult['mes_pmc']}` · "
            f"corte `{ult['fecha_corte']}` · estado `{ult['estado']}` · fin `{ult['fin'] or '-'}`"
        )
    else:
        st.info("Todavía no hay corridas. Andá a **Corridas** para lanzar la primera.")

# --- Fila 2: OC y maestro ------------------------------------------------
st.subheader("Órdenes de compra")
tarjetas_kpi([
    ("OC abiertas", estado["oc_abiertas"], None),
    ("OC no informadas", estado["oc_no_informadas"],
     "pendientes de confirmar" if estado["oc_no_informadas"] else None),
    ("OC 'confirmar' sin fecha", estado["oc_confirmar"],
     "en Calidad de datos" if estado["oc_confirmar"] else None),
])

st.subheader("Maestro de productos")
tarjetas_kpi([
    ("SKU en el maestro", estado["productos"], None),
    ("SKU sin clasificar (sin costo)", estado["sku_sin_clasificar"],
     "revisar" if estado["sku_sin_clasificar"] else None),
    ("Familias FMG sin SKU", calidad["familias_sin_sku"],
     "ver Familias FMG" if calidad["familias_sin_sku"] else None),
])

# --- Nota operativa ------------------------------------------------------
st.divider()
with st.expander("¿Cómo usar la app?"):
    st.markdown("""
1. **Cargas** → subí tus archivos a `PMC/Entrada`, tocá **Actualizar**. La app registra
   qué procesó en tu base local (otras PCs lo hacen cuando abren su app).
2. **Calidad** → revisá SKU sin costo, OC no informadas, familias sin SKU.
3. **Parámetros** → editá meses de cobertura, plazos, presupuesto, etc. Los cambios
   se replican a los otros equipos vía `PMC/Config/cambios/`.
4. **Corridas** → tocá **Correr PMC** y mirá los resultados en **Resultados**.
5. **Escenarios** → probá "¿qué pasa si cambio esto?" sin alterar la corrida oficial.
    """)
