"""Lector de `FMG` (faltante de mercadería en góndola).

Estructura:
- Una hoja por local: `FMG AEP`, `MDZ`, `TUC`, `BRC`, `IGR`, `CBA`, `SLA`.
- Columnas: RUBRO, MARCA, CODIGO, DESCRIPCION.
- Cuando `CODIGO == 'X'` es una **familia**: el nombre de la familia es la DESCRIPCION.
  Las familias se guardan aparte (`fmg_familia`); la asignación SKU la hace un usuario
  desde la app (regla C7, 14/12/26).

El archivo no trae el mínimo — eso viene del archivo `Niveles FMG` o se carga en la app.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import LecturaResultado, RechazoArchivo, abrir_libro, _s, _sku

# Mapeo hoja → código de local (CLAUDE.md §3.4 fuente='fmg')
HOJA_A_LOCAL = {
    "FMG AEP": "D07",
    "MDZ": "D10",
    "TUC": "D14",
    "BRC": "D20",
    "IGR": "D25",
    "CBA": "D30",
    "SLA": "D35",
}


def leer(path: Path, fecha_corte: dt.date) -> LecturaResultado:
    wb = abrir_libro(path)

    filas_sku: list[dict] = []
    filas_familia: list[dict] = []
    warnings: list[str] = []

    hojas_vistas: list[str] = []
    for nombre in wb.sheet_names:
        if nombre not in HOJA_A_LOCAL:
            warnings.append(f"Hoja {nombre!r} no mapea a ningún local - se ignora")
            continue
        local = HOJA_A_LOCAL[nombre]
        hojas_vistas.append(nombre)
        rows = wb.get_sheet_by_name(nombre).to_python()
        if not rows:
            continue
        # Buscamos el header: fila donde arranca con RUBRO/MARCA/CODIGO/DESCRIPCION.
        # Las hojas del archivo suelen tener una o dos filas de título.
        fila_header = None
        for i, r in enumerate(rows[:10]):
            vals = [_s(x).upper() for x in r[:4]]
            if vals[:4] == ["RUBRO", "MARCA", "CODIGO", "DESCRIPCION"]:
                fila_header = i
                break
        if fila_header is None:
            warnings.append(f"Hoja {nombre!r}: no se encontró header RUBRO/MARCA/CODIGO/DESCRIPCION")
            continue

        for r in rows[fila_header + 1:]:
            if len(r) < 4:
                continue
            rubro = _s(r[0])
            marca = _s(r[1])
            codigo = _s(r[2])
            descripcion = _s(r[3])
            if not codigo and not descripcion:
                continue
            if codigo.upper() == "X":
                # Es una familia: la clave es la DESCRIPCION.
                if not descripcion:
                    continue
                filas_familia.append({
                    "local_codigo": local,
                    "familia": descripcion,
                    "descripcion_generica": descripcion,
                    "rubro_txt": rubro,
                    "marca_txt": marca,
                })
            else:
                filas_sku.append({
                    "local_codigo": local,
                    "sku": _sku(codigo),
                    "descripcion": descripcion,
                    "rubro_txt": rubro,
                    "marca_txt": marca,
                })

    if not hojas_vistas:
        raise RechazoArchivo(
            f"Ninguna hoja mapea a local. Hojas: {wb.sheet_names}. "
            f"Esperaba al menos una de {list(HOJA_A_LOCAL)}"
        )

    return LecturaResultado(
        tipo="fmg",
        fecha_corte=fecha_corte,
        filas=[*filas_sku, *filas_familia],  # cargador distingue por 'sku' vs 'familia'
        warnings=warnings,
        filas_rechazadas=0,
        resumen={
            "hojas": hojas_vistas,
            "filas_sku": len(filas_sku),
            "filas_familia": len(filas_familia),
            "familias_unicas": len({f["familia"] for f in filas_familia}),
        },
    )
