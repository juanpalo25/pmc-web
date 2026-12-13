"""Chequeo rápido post-migración (no es un test, solo imprime contadores)."""
from __future__ import annotations

from pmc import db


def main() -> int:
    conn = db.connect()
    try:
        preguntas = [
            ("Productos totales",            "SELECT COUNT(*) FROM producto"),
            ("Productos Sin clasificar",     "SELECT COUNT(*) FROM producto WHERE modalidad='Sin clasificar'"),
            ("Productos Compra",             "SELECT COUNT(*) FROM producto WHERE modalidad='Compra'"),
            ("Productos Consignacion",       "SELECT COUNT(*) FROM producto WHERE modalidad='Consignacion'"),
            ("Proveedores",                  "SELECT COUNT(*) FROM proveedor"),
            ("Marcas",                       "SELECT COUNT(*) FROM marca"),
            ("Param total",                  "SELECT COUNT(*) FROM param WHERE nivel='total'"),
            ("Param rubro",                  "SELECT COUNT(*) FROM param WHERE nivel='rubro'"),
            ("Proveedores con plazo propio", "SELECT COUNT(*) FROM param_proveedor_cond WHERE plazo_dias IS NOT NULL"),
            ("Venta mensual: meses",         "SELECT COUNT(DISTINCT aaaamm) FROM venta_mensual"),
            ("Venta mensual: SKU únicos",    "SELECT COUNT(DISTINCT sku) FROM venta_mensual"),
            ("Forecast filas",               "SELECT COUNT(*) FROM forecast"),
            ("Forecast meses",               "SELECT COUNT(DISTINCT mes) FROM forecast"),
            ("OC semilla (Pendientes)",      "SELECT COUNT(*) FROM oc_linea WHERE origen='migracion_pendientes'"),
            ("OC con confirmar=1",           "SELECT COUNT(*) FROM oc_linea WHERE confirmar=1"),
            ("FMG filas",                    "SELECT COUNT(*) FROM fmg"),
            ("Marcas sin reposicion",        "SELECT COUNT(*) FROM marcas_sin_reposicion WHERE activa=1"),
            ("Carga migracion_inicial",      "SELECT id, filas_ok FROM carga WHERE tipo='migracion_inicial'"),
        ]
        for etiqueta, q in preguntas:
            val = conn.execute(q).fetchone()
            print(f"  {etiqueta:35s} {tuple(val)}")

        print("\n  Configuración (nivel=total):")
        for r in conn.execute("SELECT clave, valor FROM param WHERE nivel='total' ORDER BY clave"):
            print(f"    {r['clave']:35s} {r['valor']}")

        print("\n  Rubros (meses de cobertura):")
        for r in conn.execute(
            "SELECT nivel_valor, valor FROM param WHERE nivel='rubro' AND clave='meses_cobertura' ORDER BY nivel_valor"
        ):
            print(f"    {r['nivel_valor']:20s} {r['valor']}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
