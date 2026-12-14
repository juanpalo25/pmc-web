"""Pantalla Calidad de datos — lo que hay que resolver antes de una corrida confiable."""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import pandas as pd
import streamlit as st

from componentes import asegurar_migraciones, conexion, setup_pagina
from pmc.app.consultas import (
    familias_sin_sku,
    oc_confirmar_sin_reestimada,
    oc_no_informadas,
    resumen_calidad,
    sku_sin_costo,
)

setup_pagina("Calidad", "🧪")
asegurar_migraciones()

st.title("Calidad de datos")
st.caption("Cosas a mirar antes de la próxima corrida. Cada tabla se puede descargar.")

conn = conexion()
r = resumen_calidad(conn)

# Badges de resumen
st.columns(4)
col1, col2, col3, col4 = st.columns(4)
col1.metric("SKU sin costo (activos)", r["sku_sin_costo"])
col2.metric("OC no informadas", r["oc_no_informadas"])
col3.metric("OC 'confirmar' sin fecha", r["oc_confirmar"])
col4.metric("Familias FMG sin SKU", r["familias_sin_sku"])

st.divider()

tabs = st.tabs([
    f"SKU sin costo ({r['sku_sin_costo']})",
    f"OC no informadas ({r['oc_no_informadas']})",
    f"OC confirmar sin fecha ({r['oc_confirmar']})",
    f"Familias sin SKU ({r['familias_sin_sku']})",
])


def _descargar(df: pd.DataFrame, nombre: str) -> None:
    st.download_button(
        "⬇️ Descargar CSV",
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name=nombre,
        mime="text/csv",
    )


# --- Tab 1: SKU sin costo ------------------------------------------------
with tabs[0]:
    st.markdown("**Productos activos sin costo** — no se pueden emitir en una OC de compra "
                "hasta que alguien los complete (o se marquen como consignación).")
    filas = sku_sin_costo(conn)
    if not filas:
        st.success("No hay SKU activos sin costo.")
    else:
        df = pd.DataFrame(filas).rename(columns={
            "sku": "SKU", "descripcion": "Descripción",
            "rubro_codigo": "Rubro", "proveedor_codigo": "Proveedor",
            "marca_codigo": "Marca", "modalidad": "Modalidad",
            "stock_total": "Stock total", "unidades_vendidas": "Venta histórica",
        }).drop(columns=["activo"])
        st.caption(f"{len(df)} SKU")
        st.dataframe(df, hide_index=True, use_container_width=True, height=500)
        _descargar(df, "sku_sin_costo.csv")

# --- Tab 2: OC no informadas ---------------------------------------------
with tabs[1]:
    st.markdown("**OC que no vinieron en el último `Emitidos` dentro de la ventana de 2 meses** — "
                "probablemente anuladas. Confirmá en el sistema o cerralas acá (próxima versión).")
    filas = oc_no_informadas(conn)
    if not filas:
        st.success("No hay OC marcadas como no informadas.")
    else:
        df = pd.DataFrame(filas)[[
            "oc", "sku", "descripcion", "destino", "fecha_oc_iso",
            "cantidad_pedida", "pendiente", "monto_pendiente",
            "proveedor_codigo", "rubro_codigo",
        ]].rename(columns={
            "oc": "OC", "sku": "SKU", "descripcion": "Descripción",
            "destino": "Destino", "fecha_oc_iso": "Fecha OC",
            "cantidad_pedida": "Pedido", "pendiente": "Pendiente",
            "monto_pendiente": "Monto pend.", "proveedor_codigo": "Proveedor",
            "rubro_codigo": "Rubro",
        })
        st.caption(f"{len(df)} líneas · monto total pendiente: "
                   f"${df['Monto pend.'].sum():,.0f}")
        st.dataframe(df, hide_index=True, use_container_width=True, height=500)
        _descargar(df, "oc_no_informadas.csv")

# --- Tab 3: OC confirmar sin fecha reestimada ----------------------------
with tabs[2]:
    st.markdown("**OC marcadas 'Confirmar antes de contar' sin fecha reestimada** — "
                "el motor las ignora hoy. En Parámetros podés darles una fecha o cerrarlas.")
    filas = oc_confirmar_sin_reestimada(conn)
    if not filas:
        st.success("No hay OC marcadas 'confirmar' sin fecha reestimada.")
    else:
        df = pd.DataFrame(filas)[[
            "oc", "sku", "descripcion", "destino", "fecha_oc_iso",
            "cantidad_pedida", "pendiente", "proveedor_codigo",
        ]].rename(columns={
            "oc": "OC", "sku": "SKU", "descripcion": "Descripción",
            "destino": "Destino", "fecha_oc_iso": "Fecha OC",
            "cantidad_pedida": "Pedido", "pendiente": "Pendiente",
            "proveedor_codigo": "Proveedor",
        })
        st.caption(f"{len(df)} líneas")
        st.dataframe(df, hide_index=True, use_container_width=True, height=500)
        _descargar(df, "oc_confirmar.csv")

# --- Tab 4: Familias FMG sin SKU -----------------------------------------
with tabs[3]:
    st.markdown("**Familias FMG X con mínimo cargado pero sin SKU asignados** — "
                "al armar la entrada del motor, estas familias se ignoran. "
                "Confirmá las asignaciones en **Familias FMG** (Fase 3).")
    filas = familias_sin_sku(conn)
    if not filas:
        st.success("Todas las familias FMG con mínimo tienen al menos un SKU asignado.")
    else:
        df = pd.DataFrame(filas).rename(columns={
            "local_codigo": "Local", "familia": "Familia",
            "minimo": "Mínimo", "descripcion_generica": "Descripción",
            "sku_asignados": "SKU asignados",
        })
        st.caption(f"{len(df)} familias")
        st.dataframe(df, hide_index=True, use_container_width=True, height=500)
        _descargar(df, "familias_sin_sku.csv")
