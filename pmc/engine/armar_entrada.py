"""Arma el JSON de entrada para `Calculo_PMC.js` a partir de la base SQLite.

Stub de Fase 0: la implementación real es Fase 1 (paridad). La estructura esperada
replica lo que hoy produce `Actualizar_PMC.ps1`:

    {
      "Configuracion":      [[valor, ...], ...],    # fila 7 en adelante del Excel
      "Rubros":             [...],
      "Proveedores":        [...],
      "Cobertura":          [...],
      "Productos":          [...],
      "Stock":              [...],
      "FMG":                [...],
      "Pendientes":         [...],
      "Forecast":           [...],
      "Lanzamientos":       [...],
      "Acciones":           [...],
      "PagoEspecial":       [...],
      "VentasMes":          [...],
      "Presupuesto":        [...],
      "OCEmitidas":         [...],
      "MarcasSinReposicion":[...],
      "Esenciales":         [...],
      "Historial":          [[Mes, Local, SKU, Unidades, Facturacion], ...]
    }

Las fechas se escriben como serial Excel (días desde 1899-12-30).
"""
from __future__ import annotations

from pathlib import Path


def armar(db_path: Path, output_path: Path) -> None:  # pragma: no cover
    raise NotImplementedError("Se implementa en la Fase 1 (paridad).")
