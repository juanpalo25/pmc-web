"""Lector de `Emitidos vs Entregado PMC`.

Estructura confirmada:
- Fila 0: título con rango de fechas (ignorar).
- Fila 2: filtros (ignorar).
- Fila 4: header ('Cant Ped', 'Cant Verif', 'Pend', 'Stck' en cols 10-13).
- Fila 5+: datos — 0 rubro · 1 proveedor · 2 **destino** · 3 **OC** · 4 **SKU** · 5 marca ·
  6 descripción · 7 **fecha emisión (H)** (txt `02-OCT-2026`) · 8 **fecha verificación (I)** (txt) ·
  9 costo (txt `"165,00"`) · 10 cant_pedida · 11 cant_verificada · 12 pendiente · 13 stock.
- Descartar filas `rubro.lower()` empieza por "total orden" o "suma".
- La col. I solo vale si cant_verificada > 0 (en las no verificadas trae fechas viejas).
- Excluye destinos WEB y VDE.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import (
    LecturaResultado, RechazoArchivo, abrir_libro,
    num_coma_decimal, parsear_fecha_es, _s, _sku,
)

FILA_PRIMER_DATO = 5
DESTINOS_EXCLUIDOS = {"WEB", "VDE"}

# Destinos del alcance que mapea `map_local` fuente='emitidos' (defensivo; si llega otro,
# el lector lo deja igual y el cargador lo mapea con lo que haya o lo rechaza).


def _es_fila_resumen(rubro: str, sku: str = "") -> bool:
    r = rubro.lower().strip()
    s = sku.lower().strip()
    return (r.startswith("total orden") or r.startswith("suma") or r == ""
            or s.startswith("total orden") or s.startswith("suma"))


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)
    nombres = wb.sheet_names
    if not nombres:
        raise RechazoArchivo("El archivo no tiene hojas")
    rows = wb.get_sheet_by_name(nombres[0]).to_python()
    if len(rows) <= FILA_PRIMER_DATO:
        raise RechazoArchivo("Hoja con menos filas de las esperadas")

    filas: list[dict] = []
    warnings: list[str] = []
    rechazadas = 0
    fecha_emision_min: dt.date | None = None

    for i, r in enumerate(rows[FILA_PRIMER_DATO:], start=FILA_PRIMER_DATO):
        if len(r) < 14:
            rechazadas += 1
            continue
        rubro_txt = _s(r[0])
        destino_txt = _s(r[2])
        oc = _s(r[3])
        sku = _sku(r[4])
        if _es_fila_resumen(rubro_txt, sku):
            continue
        if not oc or not sku:
            rechazadas += 1
            continue
        if destino_txt.upper() in DESTINOS_EXCLUIDOS:
            continue

        fecha_emision = parsear_fecha_es(r[7])
        fecha_verificacion = parsear_fecha_es(r[8])
        if fecha_emision is None:
            warnings.append(f"Fila {i}: fecha de emisión inválida {r[7]!r} (OC {oc}, SKU {sku})")
            rechazadas += 1
            continue
        if fecha_emision_min is None or fecha_emision < fecha_emision_min:
            fecha_emision_min = fecha_emision

        cant_pedida = num_coma_decimal(r[10]) or 0.0
        cant_verificada = num_coma_decimal(r[11]) or 0.0
        pendiente = num_coma_decimal(r[12]) or 0.0
        stock = num_coma_decimal(r[13])
        costo = num_coma_decimal(r[9])

        # La col I (fecha verificación) solo vale si verificada > 0 (CLAUDE.md §3).
        if cant_verificada <= 0:
            fecha_verificacion = None

        filas.append({
            "oc": oc,
            "sku": sku,
            "destino_txt": destino_txt,
            "fecha_emision": fecha_emision,
            "fecha_verificacion": fecha_verificacion,
            "costo": costo,
            "cant_pedida": cant_pedida,
            "cant_verificada": cant_verificada,
            "pendiente": pendiente,
            "stock_en_destino": stock,
            "rubro_txt": rubro_txt,
            "proveedor_txt": _s(r[1]),
            "marca_txt": _s(r[5]),
            "descripcion": _s(r[6]),
        })

    return LecturaResultado(
        tipo="emitidos",
        fecha_corte=fecha_corte,
        filas=filas,
        warnings=warnings,
        filas_rechazadas=rechazadas,
        resumen={
            "filas_leidas": len(filas),
            "oc_unicas": len({f["oc"] for f in filas}),
            "skus_unicos": len({f["sku"] for f in filas}),
            "fecha_emision_min": fecha_emision_min.isoformat() if fecha_emision_min else None,
            "fecha_emision_max": max((f["fecha_emision"].isoformat() for f in filas), default=None),
        },
    )
