-- Familias X del archivo FMG (regla C7 de las definiciones 14/12/26).
-- `familia` = texto de la columna DESCRIPCION cuando CODIGO='X' (ej.: "AUTOS HOTWHEELS",
-- "CARRY ON", "Contigo MATTERHORN COLORES").
-- La asignación SKU → familia la confirma un usuario desde la app (Fase 3) y se
-- comparte como evento append-only en PMC/Config/cambios/.

CREATE TABLE fmg_familia (
    version INTEGER NOT NULL,       -- misma versión que fmg (mismo archivo FMG)
    local_codigo TEXT NOT NULL REFERENCES local(codigo),
    familia TEXT NOT NULL,          -- texto literal de DESCRIPCION del archivo
    minimo REAL,                    -- del archivo Niveles FMG o editado en la app
    descripcion_generica TEXT,
    carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (version, local_codigo, familia)
);
CREATE INDEX idx_fmg_familia_local ON fmg_familia(local_codigo, familia);

CREATE TABLE fmg_familia_sku (
    familia TEXT NOT NULL,
    sku TEXT NOT NULL,
    confirmado_por TEXT,            -- os.getlogin() del usuario que aprobó la asignación
    confirmado_en TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (familia, sku)
);
CREATE INDEX idx_fmg_familia_sku_sku ON fmg_familia_sku(sku);
