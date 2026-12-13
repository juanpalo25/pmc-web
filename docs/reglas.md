# Reglas y decisiones

Reglas de negocio nuevas o ambiguas con su origen (código del kit, doc del jefe, decisión conversada). Las que ya están documentadas en `CLAUDE.md` no se repiten acá, solo se referencian.

## Fase 0

- La migración inicial del `Modelo_PMC.xlsx` **solo** carga configuración, parámetros, maestro de productos, semilla de OC (hoja `Pendientes`), forecast de dic-26 y el histórico de ventas (`Historico_PMC.csv`). Stock, OCEmitidas y VentasMes **no** se migran: vienen de los exportes semanales en la Fase 2.  
  Origen: `CLAUDE.md` §3 tabla "Equivalencia entre hojas de entrada y la nueva fuente" + Fase 0.

- `Calculo_PMC.js` se versiona tal cual en `pmc/engine/`. No se modifica hasta Fase 5. Diferencia esperada al comparar con el libro: "Transicion" (motor) vs "Transición" (libro) — se normaliza al comparar.  
  Origen: `CLAUDE.md` §3 ("Paridad comprobada") y §8.
