"""Arma el JSON de entrada para `Calculo_PMC.js` desde la base SQLite.

Reproduce exactamente la estructura que hoy produce `Actualizar_PMC.ps1` leyendo el
Excel. Cada clave es `list[list[Any]]` con la misma cantidad de columnas y el mismo
orden de filas que el libro (`ORDER BY rowid` para las tablas migradas en orden Excel,
`ORDER BY orden` para las de staging).

Uso:
    python -m pmc.engine.armar_entrada --salida input.json
    python -m pmc.engine.armar_entrada --salida input.json --mes-pmc 46388 --corte 46358
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from pmc import db

# Claves y ancho esperado (debe coincidir con el POC y el motor).
ANCHO_HOJA: dict[str, int] = {
    "Configuracion": 2,
    "Rubros": 5,
    "Proveedores": 5,
    "Cobertura": 3,
    "Productos": 9,
    "Stock": 3,
    "FMG": 5,
    "Pendientes": 13,
    "Forecast": 13,
    "Lanzamientos": 10,
    "Acciones": 9,
    "PagoEspecial": 5,
    "VentasMes": 5,
    "Presupuesto": 7,
    "OCEmitidas": 11,
    "MarcasSinReposicion": 4,
    "Esenciales": 5,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _desempacar_valor(valor_json: str) -> Any:
    """`param.valor` se guardó como JSON. Si es string literal, devuelve el string crudo."""
    if valor_json is None:
        return ""
    try:
        return json.loads(valor_json)
    except (TypeError, ValueError):
        return valor_json


def _sino(x: Any) -> str:
    """Convierte 1/0 (entero en la BD) a 'Sí'/'No' como espera el motor.

    Nota: el Excel del kit mezcla 'Sí' / 'No' / '' para campos booleanos en Pendientes
    (artefacto de carga manual). El motor los trata idénticamente vía `yes()`.
    """
    return "Sí" if (x and int(x) == 1) else "No"


def _o_vacio(x: Any) -> Any:
    """None → '' (como el Excel). Resto, tal cual."""
    return "" if x is None else x


def _fila_padding(fila: list[Any], ancho: int) -> list[Any]:
    """Completa con '' hasta `ancho` columnas."""
    if len(fila) >= ancho:
        return fila[:ancho]
    return fila + [""] * (ancho - len(fila))


# ---------------------------------------------------------------------------
# Constructores por hoja
# ---------------------------------------------------------------------------


def _hoja_configuracion(conn: sqlite3.Connection, override: dict[str, Any]) -> list[list[Any]]:
    rows = conn.execute(
        "SELECT clave, valor FROM param WHERE nivel = 'total' ORDER BY rowid;"
    ).fetchall()
    out: list[list[Any]] = []
    overridden = {k: v for k, v in override.items()}
    vistas: set[str] = set()
    for r in rows:
        clave = r["clave"]
        valor = _desempacar_valor(r["valor"])
        if clave in overridden:
            valor = overridden[clave]
        vistas.add(clave)
        out.append([clave, _o_vacio(valor)])
    # Si hay override para una clave que no estaba en la BD, la agregamos al final.
    for k, v in overridden.items():
        if k not in vistas:
            out.append([k, _o_vacio(v)])
    return out


def _hoja_rubros(conn: sqlite3.Connection,
                 meses_cobertura_total: float | None = None) -> list[list[Any]]:
    """`[nombre_kit, meses_cobertura, emisiones_base, max_emisiones, top10_emision_extra_Si/No]`.

    Si `meses_cobertura_total` está presente, reemplaza el `meses` de TODOS los rubros.
    Se usa para escenarios "¿qué pasa si bajo la cobertura a N meses en todo?".
    """
    rubros = conn.execute("SELECT codigo, nombre FROM rubro ORDER BY rowid;").fetchall()
    # pre-cargo los params por rubro
    params: dict[tuple[str, str], Any] = {}
    for p in conn.execute(
        "SELECT clave, nivel_valor, valor FROM param WHERE nivel = 'rubro';"
    ):
        params[(p["clave"], p["nivel_valor"])] = _desempacar_valor(p["valor"])
    out: list[list[Any]] = []
    for r in rubros:
        codigo = r["codigo"]
        nombre_kit = r["nombre"]
        if meses_cobertura_total is not None:
            meses = meses_cobertura_total
        else:
            meses = params.get(("meses_cobertura", codigo), "")
        base = params.get(("emisiones_base", codigo), "")
        maxim = params.get(("max_emisiones", codigo), "")
        top10 = params.get(("top10_emision_extra", codigo), 0)
        out.append([
            nombre_kit,
            _o_vacio(meses),
            _o_vacio(base),
            _o_vacio(maxim),
            _sino(top10),
        ])
    return out


def _habiles_a_corridos(habiles: float | None) -> int | None:
    """Convierte días hábiles (L-V) a corridos: `ceil(h * 7 / 5)`.

    Hasta la Fase 5 punto 3 el motor trabaja en días corridos. Esta función se usa al
    emitir la hoja `Proveedores`: si hay `plazo_habiles` cargado, prevalece sobre el
    valor histórico de `plazo_dias` (que viene del kit y ya está en corridos).
    """
    if habiles is None:
        return None
    import math
    return math.ceil(float(habiles) * 7 / 5)


def _hoja_proveedores(conn: sqlite3.Connection) -> list[list[Any]]:
    """`[nombre, lead, verify, terms, method]`. Sale por rowid de param_proveedor_cond.

    Si el proveedor tiene `plazo_habiles` / `verificacion_habiles` cargados, se emiten
    convertidos a corridos (ceil × 7 / 5). Caso contrario, se usa el valor histórico
    `*_dias` que trae la migración del kit."""
    out: list[list[Any]] = []
    for r in conn.execute(
        """
        SELECT proveedor_codigo, plazo_dias, verificacion_dias, pago_terms, pago_metodo,
               plazo_habiles, verificacion_habiles
        FROM param_proveedor_cond ORDER BY rowid;
        """
    ):
        plazo_habiles = r["plazo_habiles"] if "plazo_habiles" in r.keys() else None
        verif_habiles = r["verificacion_habiles"] if "verificacion_habiles" in r.keys() else None
        plazo = _habiles_a_corridos(plazo_habiles) if plazo_habiles is not None else r["plazo_dias"]
        verif = _habiles_a_corridos(verif_habiles) if verif_habiles is not None else r["verificacion_dias"]
        out.append([
            r["proveedor_codigo"],
            _o_vacio(plazo),
            _o_vacio(verif),
            _o_vacio(r["pago_terms"]),
            _o_vacio(r["pago_metodo"]),
        ])
    return out


def _hoja_cobertura(conn: sqlite3.Connection) -> list[list[Any]]:
    """`[rubro_kit, proveedor, meses]`."""
    out: list[list[Any]] = []
    for r in conn.execute(
        """
        SELECT ru.nombre AS rubro_kit, c.proveedor_codigo, c.meses
        FROM cobertura_rubro_prov c JOIN rubro ru ON ru.codigo = c.rubro_codigo
        ORDER BY c.rowid;
        """
    ):
        out.append([r["rubro_kit"], r["proveedor_codigo"], r["meses"]])
    return out


def _hoja_productos(conn: sqlite3.Connection) -> list[list[Any]]:
    """`[sku, rubro_kit, proveedor, marca, modalidad_kit, activo_Si/No, costo, fecha_alta, peso_sku_nuevo]`."""
    out: list[list[Any]] = []
    for r in conn.execute(
        """
        SELECT p.sku, ru.nombre AS rubro_kit, p.proveedor_codigo, p.marca_codigo,
               p.modalidad_kit, p.activo, p.costo, p.fecha_alta, p.peso_sku_nuevo
        FROM producto p JOIN rubro ru ON ru.codigo = p.rubro_codigo
        ORDER BY p.rowid;
        """
    ):
        out.append([
            r["sku"],
            r["rubro_kit"],
            r["proveedor_codigo"],
            r["marca_codigo"],
            r["modalidad_kit"] or "",
            _sino(r["activo"]),
            _o_vacio(r["costo"]),
            _o_vacio(r["fecha_alta"]),
            _o_vacio(r["peso_sku_nuevo"]),
        ])
    return out


def _hoja_staging(conn: sqlite3.Connection, hoja: str) -> list[list[Any]]:
    ancho = ANCHO_HOJA[hoja]
    out: list[list[Any]] = []
    for r in conn.execute(
        "SELECT valores_json FROM _kit_hoja_raw WHERE hoja = ? ORDER BY orden;",
        (hoja,),
    ):
        fila = json.loads(r["valores_json"])
        # `_o_vacio` por si venían Nones del openpyxl
        fila = [_o_vacio(x) for x in fila]
        out.append(_fila_padding(fila, ancho))
    return out


def _fmg_version_max(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT MAX(version) AS v FROM fmg;").fetchone()
    v = row["v"] if row else None
    if v is not None:
        return int(v)
    row = conn.execute("SELECT MAX(version) AS v FROM fmg_familia;").fetchone()
    return int(row["v"]) if row and row["v"] is not None else None


def _mes_corte_stock(conn: sqlite3.Connection, override_corte: int | None) -> int | None:
    """AAAAMM del mes del corte de stock (desde param o override)."""
    import datetime as dt
    epoch = dt.datetime(1899, 12, 30).date()
    serial = override_corte
    if serial is None:
        row = conn.execute(
            "SELECT valor FROM param WHERE nivel='total' AND clave='Corte de stock';"
        ).fetchone()
        if not row:
            return None
        v = _desempacar_valor(row["valor"])
        try:
            serial = int(float(v))
        except (TypeError, ValueError):
            return None
    try:
        fecha = epoch + dt.timedelta(days=int(serial))
    except (OverflowError, ValueError):
        return None
    return fecha.year * 100 + fecha.month


def _mes_anterior(aaaamm: int) -> int:
    anio, mes = divmod(aaaamm, 100)
    if mes == 1:
        return (anio - 1) * 100 + 12
    return anio * 100 + (mes - 1)


def _reparto_mayor_resto(total: int, pesos: list[float]) -> list[int]:
    """Reparto proporcional con mayor resto. Si suma(pesos) = 0, reparto igualitario.
    Al menos 1 por SKU si total ≥ len(pesos).
    """
    n = len(pesos)
    if n == 0 or total <= 0:
        return [0] * n
    suma = sum(pesos)
    if suma <= 0:
        # reparto igualitario con mayor resto en los primeros
        base = total // n
        resto = total - base * n
        return [base + (1 if i < resto else 0) for i in range(n)]
    exact = [total * (w / suma) for w in pesos]
    enteros = [int(e) for e in exact]
    restos = [(exact[i] - enteros[i], i) for i in range(n)]
    sobra = total - sum(enteros)
    restos.sort(key=lambda x: (-x[0], x[1]))
    for k in range(sobra):
        enteros[restos[k][1]] += 1
    # Garantizar mínimo 1 si total ≥ n (cada SKU asignado debe tener al menos 1
    # unidad de mínimo para que la familia tenga sentido — ver CLAUDE.md §4b, punto 8).
    if total >= n:
        for i in range(n):
            if enteros[i] == 0:
                # tomamos 1 del mayor
                j = enteros.index(max(enteros))
                enteros[j] -= 1
                enteros[i] += 1
    return enteros


def _hoja_fmg(conn: sqlite3.Connection, corte_override: int | None = None) -> list[list[Any]]:
    """`[sku, local, minimo, desde, hasta]`.

    - Toma la última versión de FMG (`MAX(version)`).
    - Para cada **familia** con mínimo y SKU asignados (`fmg_familia_sku`), reparte el
      mínimo entre sus SKU según la venta de los últimos 3 meses en ese local
      (mayor resto, mínimo 1 si total ≥ cantidad de SKU asignados). Emite N filas SKU.
    - Si una familia tiene mínimo pero NO tiene SKU asignados → se omite (va a quedar
      visible en la pantalla Calidad de datos de Fase 3).
    """
    out: list[list[Any]] = []
    version = _fmg_version_max(conn)
    if version is None:
        return out

    # 1) Filas SKU normales de la versión activa
    for r in conn.execute(
        """
        SELECT sku, local_codigo, minimo
        FROM fmg WHERE version = ? ORDER BY rowid;
        """,
        (version,),
    ):
        out.append([r["sku"], r["local_codigo"], _o_vacio(r["minimo"]), "", ""])

    # 2) Reparto de familias
    familias = conn.execute(
        """
        SELECT local_codigo, familia, minimo FROM fmg_familia
        WHERE version = ? AND minimo IS NOT NULL
        ORDER BY local_codigo, familia;
        """,
        (version,),
    ).fetchall()
    if not familias:
        return out

    # Pre-cargo asignaciones por familia
    asignaciones: dict[str, list[str]] = {}
    for r in conn.execute("SELECT familia, sku FROM fmg_familia_sku;"):
        asignaciones.setdefault(r["familia"], []).append(r["sku"])

    # Mes del corte para ventana de 3 meses
    mes_c = _mes_corte_stock(conn, corte_override)
    tres_meses: list[int] = []
    if mes_c is not None:
        m = mes_c
        for _ in range(3):
            m = _mes_anterior(m)
            tres_meses.append(m)

    for fam in familias:
        skus = asignaciones.get(fam["familia"], [])
        if not skus:
            continue
        # Ventas 3m por SKU en ese local
        pesos: list[float] = []
        if tres_meses:
            q = f"""
                SELECT sku, SUM(unidades) AS u FROM venta_mensual
                WHERE sku IN ({",".join("?" * len(skus))})
                  AND local_codigo = ? AND aaaamm IN ({",".join("?" * len(tres_meses))})
                GROUP BY sku;
            """
            ventas = {r["sku"]: r["u"] or 0.0 for r in conn.execute(
                q, (*skus, fam["local_codigo"], *tres_meses)
            )}
            pesos = [float(ventas.get(s, 0.0)) for s in skus]
        else:
            pesos = [0.0] * len(skus)
        minimo_total = int(float(fam["minimo"]) + 0.5)
        reparto = _reparto_mayor_resto(minimo_total, pesos)
        for s, m_sku in zip(skus, reparto):
            if m_sku <= 0:
                continue
            out.append([s, fam["local_codigo"], m_sku, "", ""])
    return out


def _hoja_pendientes(conn: sqlite3.Connection,
                     ignorar_confirmar: bool = False) -> list[list[Any]]:
    """`[OC, sku, fecha_emision, destino, ordered, received, fecha_dep, verified, vd,
         physical, eta, cerrada_Si/No, confirmar_Si/No]`.

    Emite '' cuando el numérico es 0 o None para alinear con el Excel.
    Si `ignorar_confirmar` es True, todas las OC emiten `confirmar='No'` → el motor
    las cuenta. Escenario para medir el impacto de las OC "a confirmar".
    """
    def num_o_vacio(x: Any) -> Any:
        if x is None or x == 0:
            return ""
        return x

    out: list[list[Any]] = []
    for r in conn.execute(
        """
        SELECT oc, sku, fecha_oc, destino, cantidad_pedida, cantidad_verificada,
               fecha_verificacion, fecha_dep, fecha_reestimada, confirmar, estado
        FROM oc_linea WHERE origen = 'migracion_pendientes' ORDER BY rowid;
        """
    ):
        # Columnas del Excel Pendientes (13):
        # 0 OC, 1 SKU, 2 fecha emision, 3 destino, 4 ordered, 5 received, 6 fecha dep,
        # 7 verified, 8 vd, 9 physical, 10 eta reestimada, 11 cerrada Si/No, 12 confirmar Si/No
        cerrada = "Sí" if r["estado"] == "cerrada" else "No"
        confirmar = "No" if ignorar_confirmar else _sino(r["confirmar"])
        verif = r["cantidad_verificada"]
        out.append([
            r["oc"],
            r["sku"],
            _o_vacio(r["fecha_oc"]),
            r["destino"],
            _o_vacio(r["cantidad_pedida"]),
            num_o_vacio(verif),                  # received
            _o_vacio(r["fecha_dep"]),            # fecha dep
            num_o_vacio(verif),                  # verified
            _o_vacio(r["fecha_verificacion"]),   # vd
            num_o_vacio(verif),                  # physical
            _o_vacio(r["fecha_reestimada"]),     # eta
            cerrada,
            confirmar,
        ])
    return out


def _hoja_forecast(conn: sqlite3.Connection) -> list[list[Any]]:
    """`[mes_serial, local, rubro_kit, base_u, base_v,
         override_u, override_v, share_u, share_v,
         apertura_u_compra, apertura_u_consigna, apertura_v_compra, apertura_v_consigna]`."""
    import datetime as dt
    epoch = dt.datetime(1899, 12, 30)
    out: list[list[Any]] = []
    for r in conn.execute(
        """
        SELECT f.mes, f.local_codigo, ru.nombre AS rubro_kit, f.unidades, f.importe,
               f.override_unidades, f.override_importe, f.share_unidades, f.share_importe,
               f.apertura_u_compra, f.apertura_u_consigna, f.apertura_v_compra, f.apertura_v_consigna
        FROM forecast f
        JOIN rubro ru ON ru.codigo = f.rubro_codigo
        JOIN forecast_version fv ON fv.version = f.version
        WHERE fv.activa = 1
        ORDER BY f.rowid;
        """
    ):
        mes = r["mes"]
        anio, mm = divmod(mes, 100)
        serial = (dt.datetime(anio, mm, 1) - epoch).days
        out.append([
            serial,
            r["local_codigo"],
            r["rubro_kit"],
            _o_vacio(r["unidades"]),
            _o_vacio(r["importe"]),
            _o_vacio(r["override_unidades"]),
            _o_vacio(r["override_importe"]),
            _o_vacio(r["share_unidades"]),
            _o_vacio(r["share_importe"]),
            _o_vacio(r["apertura_u_compra"]),
            _o_vacio(r["apertura_u_consigna"]),
            _o_vacio(r["apertura_v_compra"]),
            _o_vacio(r["apertura_v_consigna"]),
        ])
    return out


def _hoja_vacia(hoja: str) -> list[list[Any]]:
    return []


def _hoja_marcas_sin_reposicion(conn: sqlite3.Connection) -> list[list[Any]]:
    """`[marca, proveedor, activa_Si/No, nota]`. El Excel deja proveedor vacío."""
    out: list[list[Any]] = []
    for r in conn.execute(
        "SELECT marca_codigo, activa FROM marcas_sin_reposicion ORDER BY rowid;"
    ):
        out.append([r["marca_codigo"], "", _sino(r["activa"]), ""])
    return out


def _hoja_historial(conn: sqlite3.Connection) -> list[list[Any]]:
    """`[mes_serial, local, sku, unidades, facturacion]`.

    Emite como strings para alinear con el CSV (`csv.DictReader` entrega todo como texto).
    El motor consume con `n()`/`t()`, así que acepta ambas formas.
    """
    import datetime as dt
    epoch = dt.datetime(1899, 12, 30)
    out: list[list[Any]] = []
    for r in conn.execute(
        """
        SELECT aaaamm, local_codigo, sku, unidades, facturacion
        FROM venta_mensual
        WHERE es_mes_parcial = 0
        ORDER BY rowid;
        """
    ):
        anio, mm = divmod(r["aaaamm"], 100)
        serial = (dt.datetime(anio, mm, 1) - epoch).days
        unidades = r["unidades"]
        if isinstance(unidades, float) and unidades.is_integer():
            unidades = int(unidades)
        facturacion = r["facturacion"]
        if isinstance(facturacion, float) and facturacion.is_integer():
            facturacion = int(facturacion)
        out.append([str(serial), r["local_codigo"], r["sku"], str(unidades), str(facturacion)])
    return out


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


def armar(db_path: Path | None = None, override: dict[str, Any] | None = None,
          meses_cobertura_total: float | None = None,
          ignorar_confirmar: bool = False) -> dict[str, list]:
    """Arma el JSON de entrada para el motor.

    - `override`: reemplaza claves de la hoja Configuracion (`Mes PMC`, `Corte de stock`, …).
    - `meses_cobertura_total`: para escenarios, pisa el `meses` de TODOS los rubros.
    - `ignorar_confirmar`: en Pendientes emite todas con `confirmar='No'` (el motor las cuenta).
    """
    override = override or {}
    conn = db.connect(db_path)
    try:
        corte_override = override.get("Corte de stock")
        try:
            corte_override = int(float(corte_override)) if corte_override is not None else None
        except (TypeError, ValueError):
            corte_override = None
        return {
            "Configuracion":       _hoja_configuracion(conn, override),
            "Rubros":              _hoja_rubros(conn, meses_cobertura_total),
            "Proveedores":         _hoja_proveedores(conn),
            "Cobertura":           _hoja_cobertura(conn),
            "Productos":           _hoja_productos(conn),
            "Stock":               _hoja_staging(conn, "Stock"),
            "FMG":                 _hoja_fmg(conn, corte_override),
            "Pendientes":          _hoja_pendientes(conn, ignorar_confirmar),
            "Forecast":            _hoja_forecast(conn),
            "Lanzamientos":        _hoja_vacia("Lanzamientos"),
            "Acciones":            _hoja_vacia("Acciones"),
            "PagoEspecial":        _hoja_vacia("PagoEspecial"),
            "VentasMes":           _hoja_staging(conn, "VentasMes"),
            "Presupuesto":         _hoja_vacia("Presupuesto"),
            "OCEmitidas":          _hoja_staging(conn, "OCEmitidas"),
            "MarcasSinReposicion": _hoja_marcas_sin_reposicion(conn),
            "Esenciales":          _hoja_vacia("Esenciales"),
            "Historial":           _hoja_historial(conn),
        }
    finally:
        conn.close()


def escribir(salida: Path, data: dict[str, list]) -> None:
    salida.parent.mkdir(parents=True, exist_ok=True)
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def main() -> int:
    ap = argparse.ArgumentParser(description="Arma el JSON de entrada para Calculo_PMC.js desde SQLite.")
    ap.add_argument("--salida", type=Path, required=True)
    ap.add_argument("--mes-pmc", type=int, help="Override serial Excel del mes PMC (ej. 46388)")
    ap.add_argument("--corte", type=int, help="Override serial Excel del corte de stock")
    ap.add_argument("--db", type=Path, default=None)
    args = ap.parse_args()

    override: dict[str, Any] = {}
    if args.mes_pmc is not None:
        override["Mes PMC"] = args.mes_pmc
    if args.corte is not None:
        override["Corte de stock"] = args.corte

    data = armar(args.db, override)
    escribir(args.salida, data)
    resumen = {k: len(v) if isinstance(v, list) else 1 for k, v in data.items()}
    print(f"input escrito en {args.salida}")
    for k, v in resumen.items():
        print(f"  {k:24s} {v:>8d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
