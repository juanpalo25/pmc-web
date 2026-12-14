-- Eventos append-only de parámetros y listas compartidos entre los 3 equipos
-- (reemplaza al `parametros.json` único, ver definiciones 14/12/26).
--
-- Cada cambio se guarda como un archivo JSON en PMC/Config/cambios/
--   AAAAMMDD-HHMMSS_<usuario>_<uuid>.json
--   { "tabla": ..., "accion": "alta|baja|modificacion",
--     "clave": {...}, "valores": {...}, "usuario": ..., "timestamp": "ISO-8601" }
-- Cada PC procesa los archivos que todavía no aplicó (nombre del archivo como PK)
-- y los replica en su base local. Idempotente.

CREATE TABLE evento_aplicado (
    archivo TEXT PRIMARY KEY,       -- nombre del .json dentro de PMC/Config/cambios/
    ts_aplicado TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE cambio_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    archivo TEXT NOT NULL,
    tabla TEXT NOT NULL,
    accion TEXT NOT NULL CHECK (accion IN ('alta', 'baja', 'modificacion')),
    clave_json TEXT NOT NULL,       -- JSON con los campos clave
    valores_json TEXT NOT NULL,     -- JSON con los valores
    usuario TEXT NOT NULL,
    ts_evento TEXT NOT NULL,        -- timestamp del archivo (orden de aplicación)
    ts_aplicado TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(archivo)                 -- misma garantía de idempotencia
);
CREATE INDEX idx_cambio_log_tabla ON cambio_log(tabla);
CREATE INDEX idx_cambio_log_ts ON cambio_log(ts_evento);

-- Plazos en días hábiles (regla C3, 14/12/26).
-- `plazo_dias` y `verificacion_dias` quedan como caché derivado:
-- al armar la entrada del motor, si están nulos, los calcula con ceil(habiles * 7 / 5).
-- El motor sigue consumiendo corridos hasta Fase 5, punto 3.
ALTER TABLE param_proveedor_cond ADD COLUMN plazo_habiles REAL;
ALTER TABLE param_proveedor_cond ADD COLUMN verificacion_habiles REAL;
