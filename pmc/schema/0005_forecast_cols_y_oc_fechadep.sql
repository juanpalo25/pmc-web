-- Cols faltantes para paridad con el kit:
--  * forecast: override/share/apertura por modalidad (cols 5..12 de la hoja Forecast).
--  * oc_linea: fecha_dep (col 6 de Pendientes) — distinta de fecha_oc y fecha_reestimada.
-- Todas nullable: en los exportes semanales de Fase 2 vienen vacías (apertura va a desaparecer en Fase 5).

ALTER TABLE forecast ADD COLUMN override_unidades REAL;
ALTER TABLE forecast ADD COLUMN override_importe REAL;
ALTER TABLE forecast ADD COLUMN share_unidades REAL;
ALTER TABLE forecast ADD COLUMN share_importe REAL;
ALTER TABLE forecast ADD COLUMN apertura_u_compra REAL;
ALTER TABLE forecast ADD COLUMN apertura_u_consigna REAL;
ALTER TABLE forecast ADD COLUMN apertura_v_compra REAL;
ALTER TABLE forecast ADD COLUMN apertura_v_consigna REAL;

ALTER TABLE oc_linea ADD COLUMN fecha_dep INTEGER;
