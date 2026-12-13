-- Preservar el texto literal de la col Modalidad del Excel (r[4] de la hoja Productos).
-- El motor lo compara con el costo para generar la alerta "la modalidad informada difiere".
-- Si no se guarda tal cual, esa alerta puede diferir del libro.

ALTER TABLE producto ADD COLUMN modalidad_kit TEXT NOT NULL DEFAULT '';
