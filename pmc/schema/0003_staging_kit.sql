-- Staging para paridad (Fase 1): guarda hojas del Modelo_PMC.xlsx que no se migran
-- normalmente (Stock, OCEmitidas, VentasMes), tal cual aparecen en el libro.
-- En Fase 2 se usan solo como fallback cuando todavía no llegó un exporte semanal.

CREATE TABLE _kit_hoja_raw (
    hoja TEXT NOT NULL,            -- 'Stock' | 'OCEmitidas' | 'VentasMes'
    orden INTEGER NOT NULL,        -- posición de la fila en la hoja (preserva orden original)
    valores_json TEXT NOT NULL,    -- la fila como lista JSON, con la cantidad de cols original
    carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (hoja, orden)
);
CREATE INDEX idx_kit_hoja_raw_hoja ON _kit_hoja_raw(hoja);
