"""Guarda el JSON de salida de `Calculo_PMC.js` en la tabla `resultado`.

Stub de Fase 0: la implementación real es Fase 1. Por bloque de salida (PMC, DetalleOC,
AjustePMC, Prioritarios, Alertas, BajaRotacion, Excedentes, ControlForecast,
CoberturaCalc, FMGCalc, Despachos, IngresosCalc, VentaMes, VentaFutura, VentaLocal,
Seguimiento, Meta), persiste cada fila como un registro con `valores_json`.
"""
from __future__ import annotations

from pathlib import Path


def guardar(db_path: Path, output_path: Path, corrida_id: int) -> None:  # pragma: no cover
    raise NotImplementedError("Se implementa en la Fase 1 (paridad).")
