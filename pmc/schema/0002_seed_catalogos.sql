-- Semilla de catálogos y mapeos base (§2 y §3.4 de CLAUDE.md).
-- Diseño: `rubro.codigo` = nombre canónico (sin tilde, como viene en el forecast).
-- `proveedor.codigo` y `marca.codigo` = el nombre que usa el kit (lo creamos durante la migración).
-- Lo que depende del kit del jefe (productos, marcas, proveedores, forecast, etc.) lo carga
-- `importar_modelo_actual.py`.

-- Locales (7 del alcance + 2 depósitos). WEB y VDE se excluyen.
INSERT INTO local (codigo, nombre, tipo, incluido_pmc, despacho) VALUES
    ('D07', 'Aeroparque',  'local',    1, 'aep'),
    ('D10', 'Mendoza',     'local',    1, 'interior'),
    ('D14', 'Tucuman',     'local',    1, 'interior'),
    ('D20', 'Bariloche',   'local',    1, 'interior'),
    ('D25', 'Iguazu',      'local',    1, 'interior'),
    ('D30', 'Cordoba',     'local',    1, 'interior'),
    ('D35', 'Salta',       'local',    1, 'interior'),
    ('BOD', 'Deposito BOD','deposito', 1, 'na'),
    ('B21', 'Deposito B21','deposito', 1, 'na');

-- Rubros canónicos (sin tilde). Los excluidos (Regionales, Sin Valor Comercial, Servicio) no se insertan.
INSERT INTO rubro (codigo, nombre, incluido_pmc) VALUES
    ('Bebidas',      'Bebidas',      1),
    ('Comestibles',  'Comestibles',  1),
    ('Cosmetica',    'Cosmetica',    1),
    ('Deportes',     'Deportes',     1),
    ('Electronica',  'Electronica',  1),
    ('Equipajes',    'Equipajes',    1),
    ('Indumentaria', 'Indumentaria', 1),
    ('Jugueteria',   'Jugueteria',   1),
    ('Lentes',       'Lentes',       1),
    ('Perfumeria',   'Perfumeria',   1),
    ('Relojeria',    'Relojeria',    1);

-- Mapeo de local por fuente (§3.4). Cada exporte usa su propio texto para el mismo local.
INSERT INTO map_local (texto_externo, fuente, local_codigo) VALUES
    -- Stock BOD por estado
    ('BOD', 'stock_bod', 'BOD'),
    ('B21', 'stock_bod', 'B21'),
    ('D07', 'stock_bod', 'D07'),
    ('D10', 'stock_bod', 'D10'),
    ('D14', 'stock_bod', 'D14'),
    ('D20', 'stock_bod', 'D20'),
    ('D25', 'stock_bod', 'D25'),
    ('D30', 'stock_bod', 'D30'),
    ('D35', 'stock_bod', 'D35'),
    -- Stock PMC
    ('BOD', 'stock_pmc', 'BOD'),
    ('B21', 'stock_pmc', 'B21'),
    ('D07', 'stock_pmc', 'D07'),
    ('D10', 'stock_pmc', 'D10'),
    ('D14', 'stock_pmc', 'D14'),
    ('D20', 'stock_pmc', 'D20'),
    ('D25', 'stock_pmc', 'D25'),
    ('D30', 'stock_pmc', 'D30'),
    ('D35', 'stock_pmc', 'D35'),
    -- Emitidos vs Entregado
    ('AEP',  'emitidos', 'D07'),
    ('CORD', 'emitidos', 'D30'),
    ('COR',  'emitidos', 'D30'),
    ('CBA',  'emitidos', 'D30'),
    ('BARI', 'emitidos', 'D20'),
    ('BRC',  'emitidos', 'D20'),
    ('SLA',  'emitidos', 'D35'),
    ('MEND', 'emitidos', 'D10'),
    ('MDZ',  'emitidos', 'D10'),
    ('IGR',  'emitidos', 'D25'),
    ('IGUA', 'emitidos', 'D25'),
    ('TUC',  'emitidos', 'D14'),
    -- Ventas PMC
    ('AEP - Aeroparque', 'ventas', 'D07'),
    ('MDZ', 'ventas', 'D10'),
    ('TUC', 'ventas', 'D14'),
    ('BRC', 'ventas', 'D20'),
    ('IGR', 'ventas', 'D25'),
    ('CBA', 'ventas', 'D30'),
    ('SLA', 'ventas', 'D35'),
    -- Historico_PMC.csv (migración) y kit en general
    ('AEP', 'kit', 'D07'),
    ('MDZ', 'kit', 'D10'),
    ('TUC', 'kit', 'D14'),
    ('BRC', 'kit', 'D20'),
    ('IGR', 'kit', 'D25'),
    ('CBA', 'kit', 'D30'),
    ('COR', 'kit', 'D30'),
    ('CORD','kit', 'D30'),
    ('SLA', 'kit', 'D35'),
    ('BOD', 'kit', 'BOD'),
    ('B21', 'kit', 'B21'),
    ('D07', 'kit', 'D07'),
    ('D10', 'kit', 'D10'),
    ('D14', 'kit', 'D14'),
    ('D20', 'kit', 'D20'),
    ('D25', 'kit', 'D25'),
    ('D30', 'kit', 'D30'),
    ('D35', 'kit', 'D35'),
    -- Forecast
    ('AEP', 'forecast', 'D07'),
    ('MDZ', 'forecast', 'D10'),
    ('TUC', 'forecast', 'D14'),
    ('BRC', 'forecast', 'D20'),
    ('IGR', 'forecast', 'D25'),
    ('COR', 'forecast', 'D30'),
    ('SLA', 'forecast', 'D35'),
    -- FMG
    ('FMG AEP', 'fmg', 'D07'),
    ('MDZ',     'fmg', 'D10'),
    ('TUC',     'fmg', 'D14'),
    ('BRC',     'fmg', 'D20'),
    ('IGR',     'fmg', 'D25'),
    ('CBA',     'fmg', 'D30'),
    ('SLA',     'fmg', 'D35');

-- Mapeo de rubro para la migración del kit (los nombres con tilde que trae Modelo_PMC.xlsx)
-- y para el forecast (sin tilde, identidad).
INSERT INTO map_rubro (texto_externo, fuente, rubro_codigo) VALUES
    -- Del kit (como viene en Modelo_PMC.xlsx)
    ('Bebidas',       'kit', 'Bebidas'),
    ('Comestibles',   'kit', 'Comestibles'),
    ('Cosmética',     'kit', 'Cosmetica'),
    ('Cosmetica',     'kit', 'Cosmetica'),
    ('Deportes',      'kit', 'Deportes'),
    ('Electrónica',   'kit', 'Electronica'),
    ('Electronica',   'kit', 'Electronica'),
    ('Equipajes',     'kit', 'Equipajes'),
    ('Indumentaria',  'kit', 'Indumentaria'),
    ('Juguetería',    'kit', 'Jugueteria'),
    ('Jugueteria',    'kit', 'Jugueteria'),
    ('Lentes',        'kit', 'Lentes'),
    ('Perfumería',    'kit', 'Perfumeria'),
    ('Perfumeria',    'kit', 'Perfumeria'),
    ('Relojería',     'kit', 'Relojeria'),
    ('Relojeria',     'kit', 'Relojeria'),
    -- Forecast (identidad)
    ('Bebidas',      'forecast', 'Bebidas'),
    ('Comestibles',  'forecast', 'Comestibles'),
    ('Cosmetica',    'forecast', 'Cosmetica'),
    ('Deportes',     'forecast', 'Deportes'),
    ('Electronica',  'forecast', 'Electronica'),
    ('Equipajes',    'forecast', 'Equipajes'),
    ('Indumentaria', 'forecast', 'Indumentaria'),
    ('Jugueteria',   'forecast', 'Jugueteria'),
    ('Lentes',       'forecast', 'Lentes'),
    ('Perfumeria',   'forecast', 'Perfumeria'),
    ('Relojeria',    'forecast', 'Relojeria');
