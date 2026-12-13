-- Esquema inicial PMC Web. Fase 0.
-- Fechas en serial Excel (días desde 1899-12-30) para alinear con el motor.
-- Montos: enteros * 100 donde el motor lo hace (ver bv = Math.round(v*100)). Acá, por simplicidad, REAL.

PRAGMA foreign_keys = ON;

-- ============================================================================
-- CATÁLOGOS
-- ============================================================================

CREATE TABLE local (
    codigo TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK (tipo IN ('local', 'deposito')),
    incluido_pmc INTEGER NOT NULL DEFAULT 1,
    despacho TEXT NOT NULL DEFAULT 'interior' CHECK (despacho IN ('aep', 'interior', 'na'))
);

CREATE TABLE rubro (
    codigo TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    incluido_pmc INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE proveedor (
    codigo TEXT PRIMARY KEY,
    nombre TEXT NOT NULL
);

CREATE TABLE marca (
    codigo TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    proveedor_codigo TEXT REFERENCES proveedor(codigo)
);

CREATE TABLE producto (
    sku TEXT PRIMARY KEY,
    descripcion TEXT,
    rubro_codigo TEXT REFERENCES rubro(codigo),
    proveedor_codigo TEXT REFERENCES proveedor(codigo),
    marca_codigo TEXT REFERENCES marca(codigo),
    modalidad TEXT CHECK (modalidad IN ('Compra', 'Consignacion', 'Sin clasificar')),
    activo INTEGER NOT NULL DEFAULT 1,
    costo REAL,
    fecha_alta INTEGER,            -- serial excel
    peso_sku_nuevo REAL
);
CREATE INDEX idx_producto_rubro_prov ON producto(rubro_codigo, proveedor_codigo);
CREATE INDEX idx_producto_marca ON producto(marca_codigo);

-- ============================================================================
-- MAPEOS (editables en la app)
-- ============================================================================

CREATE TABLE map_local (
    texto_externo TEXT NOT NULL,
    fuente TEXT NOT NULL,          -- 'stock_bod', 'stock_pmc', 'emitidos', 'ventas', 'forecast', 'fmg', 'kpi_lead', 'kpi_buffer'
    local_codigo TEXT NOT NULL REFERENCES local(codigo),
    PRIMARY KEY (texto_externo, fuente)
);

CREATE TABLE map_rubro (
    texto_externo TEXT NOT NULL,
    fuente TEXT NOT NULL,
    rubro_codigo TEXT NOT NULL REFERENCES rubro(codigo),
    PRIMARY KEY (texto_externo, fuente)
);

CREATE TABLE map_proveedor (
    texto_externo TEXT NOT NULL,
    fuente TEXT NOT NULL,
    proveedor_codigo TEXT NOT NULL REFERENCES proveedor(codigo),
    PRIMARY KEY (texto_externo, fuente)
);

-- ============================================================================
-- CARGAS (registro por archivo ingestado o migrado)
-- ============================================================================

CREATE TABLE carga (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,            -- 'migracion_inicial', 'stock_bod', 'stock_pmc', 'emitidos', 'ventas', 'forecast', 'fmg', 'kpi_lead', 'kpi_buffer'
    archivo TEXT NOT NULL,
    hash_sha256 TEXT NOT NULL,
    fecha_corte INTEGER,
    filas_ok INTEGER NOT NULL DEFAULT 0,
    filas_rechazo INTEGER NOT NULL DEFAULT 0,
    estado TEXT NOT NULL CHECK (estado IN ('ok', 'parcial', 'error', 'ignorado')),
    mensaje TEXT,
    ts_ejecucion TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(hash_sha256, tipo)
);
CREATE INDEX idx_carga_tipo ON carga(tipo, fecha_corte);

-- ============================================================================
-- FUENTES ACUMULATIVAS
-- ============================================================================

CREATE TABLE stock_foto (
    fecha_corte INTEGER NOT NULL,
    ubicacion TEXT NOT NULL,
    sku TEXT NOT NULL,
    fuente TEXT NOT NULL,          -- 'bod_estado' | 'stock_pmc'
    cantidad REAL NOT NULL,
    costo REAL,
    carga_id INTEGER NOT NULL REFERENCES carga(id),
    PRIMARY KEY (fecha_corte, ubicacion, sku, fuente)
);
CREATE INDEX idx_stock_foto_sku ON stock_foto(sku);

CREATE TABLE oc_linea (
    oc TEXT NOT NULL,
    sku TEXT NOT NULL,
    destino TEXT NOT NULL,
    fecha_oc INTEGER,
    fecha_verificacion INTEGER,
    fecha_reestimada INTEGER,
    cantidad_pedida REAL NOT NULL DEFAULT 0,
    cantidad_verificada REAL NOT NULL DEFAULT 0,
    pendiente REAL NOT NULL DEFAULT 0,
    costo REAL,
    rubro_codigo TEXT,
    proveedor_codigo TEXT,
    confirmar INTEGER NOT NULL DEFAULT 0,
    estado TEXT NOT NULL DEFAULT 'abierta',  -- abierta | cerrada | no_informada | anulada
    origen TEXT NOT NULL DEFAULT 'emitidos', -- emitidos | migracion_pendientes
    ultima_carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (oc, sku, destino)
);
CREATE INDEX idx_oc_estado ON oc_linea(estado);
CREATE INDEX idx_oc_prov ON oc_linea(proveedor_codigo);

CREATE TABLE oc_linea_hist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    oc TEXT NOT NULL,
    sku TEXT NOT NULL,
    destino TEXT NOT NULL,
    campo TEXT NOT NULL,
    valor_viejo TEXT,
    valor_nuevo TEXT,
    carga_id INTEGER REFERENCES carga(id),
    ts TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE venta_mensual (
    aaaamm INTEGER NOT NULL,       -- AAAAMM
    local_codigo TEXT NOT NULL,
    sku TEXT NOT NULL,
    unidades REAL NOT NULL DEFAULT 0,
    facturacion REAL NOT NULL DEFAULT 0,
    es_mes_parcial INTEGER NOT NULL DEFAULT 0,
    carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (aaaamm, local_codigo, sku)
);
CREATE INDEX idx_venta_mensual_sku ON venta_mensual(sku, aaaamm);

CREATE TABLE forecast_version (
    version INTEGER PRIMARY KEY AUTOINCREMENT,
    descripcion TEXT,
    carga_id INTEGER REFERENCES carga(id),
    activa INTEGER NOT NULL DEFAULT 0,
    ts TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE forecast (
    version INTEGER NOT NULL REFERENCES forecast_version(version),
    mes INTEGER NOT NULL,          -- AAAAMM
    local_codigo TEXT NOT NULL,
    rubro_codigo TEXT NOT NULL,
    unidades REAL NOT NULL DEFAULT 0,
    importe REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (version, mes, local_codigo, rubro_codigo)
);

CREATE TABLE forecast_ajuste (
    mes INTEGER NOT NULL,
    local_codigo TEXT NOT NULL,
    rubro_codigo TEXT NOT NULL,
    unidades_override REAL,
    share_pct REAL,
    nota TEXT,
    PRIMARY KEY (mes, local_codigo, rubro_codigo)
);

CREATE TABLE fmg (
    version INTEGER NOT NULL,
    local_codigo TEXT NOT NULL,
    sku TEXT NOT NULL,
    es_generico INTEGER NOT NULL DEFAULT 0,
    descripcion_generica TEXT,
    minimo REAL,                   -- editable en la app
    carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (version, local_codigo, sku)
);

CREATE TABLE lead_time_oc (
    oc TEXT NOT NULL,
    proveedor_codigo TEXT NOT NULL,
    rubro_codigo TEXT,
    fecha_oc INTEGER,
    fecha_solicitud INTEGER,
    fecha_turno INTEGER,
    fecha_portal INTEGER,
    unidades REAL,
    sku TEXT,
    bultos REAL,
    carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (oc, proveedor_codigo)
);

CREATE TABLE ingreso_buffer (
    oc TEXT NOT NULL,
    proveedor_codigo TEXT NOT NULL,
    entregado TEXT NOT NULL CHECK (entregado IN ('AEP', 'DISA')),
    fecha_ingreso INTEGER,
    fecha_verificacion INTEGER,
    unidades REAL,
    bultos REAL,
    carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (oc, proveedor_codigo)
);

CREATE TABLE envio_sucursal (
    mes INTEGER NOT NULL,
    local_codigo TEXT NOT NULL,
    modo TEXT NOT NULL CHECK (modo IN ('aereo', 'terrestre')),
    unidades REAL,
    bultos REAL,
    carga_id INTEGER REFERENCES carga(id),
    PRIMARY KEY (mes, local_codigo, modo)
);

-- ============================================================================
-- PARÁMETROS (JERÁRQUICO SKU > MARCA > PROVEEDOR > RUBRO > TOTAL)
-- ============================================================================

CREATE TABLE param (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    clave TEXT NOT NULL,
    nivel TEXT NOT NULL CHECK (nivel IN ('sku', 'marca', 'proveedor', 'rubro', 'total')),
    nivel_valor TEXT NOT NULL DEFAULT '',
    valor TEXT NOT NULL,           -- JSON o escalar como string
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(clave, nivel, nivel_valor)
);
CREATE INDEX idx_param_clave ON param(clave);

CREATE TABLE param_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    param_id INTEGER REFERENCES param(id),
    clave TEXT NOT NULL,
    nivel TEXT NOT NULL,
    nivel_valor TEXT NOT NULL,
    valor_viejo TEXT,
    valor_nuevo TEXT,
    usuario TEXT,
    motivo TEXT,
    ts TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE param_proveedor_cond (
    proveedor_codigo TEXT PRIMARY KEY REFERENCES proveedor(codigo),
    plazo_dias INTEGER,
    verificacion_dias INTEGER,
    pago_terms TEXT,
    pago_metodo TEXT,
    override_app INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE param_oc_ajuste (
    oc TEXT NOT NULL,
    sku TEXT NOT NULL,
    destino TEXT NOT NULL,
    decision TEXT CHECK (decision IN ('contar', 'no_contar') OR decision IS NULL),
    fecha_reestimada INTEGER,
    nota TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (oc, sku, destino)
);

CREATE TABLE cobertura_rubro_prov (
    rubro_codigo TEXT NOT NULL REFERENCES rubro(codigo),
    proveedor_codigo TEXT NOT NULL REFERENCES proveedor(codigo),
    meses REAL NOT NULL,
    PRIMARY KEY (rubro_codigo, proveedor_codigo)
);

-- ============================================================================
-- TABLAS EDITABLES (lo que hoy son hojas del kit)
-- ============================================================================

CREATE TABLE esenciales (
    sku TEXT NOT NULL,
    local_codigo TEXT NOT NULL,
    minimo REAL NOT NULL,
    desde INTEGER,
    hasta INTEGER,
    PRIMARY KEY (sku, local_codigo)
);

CREATE TABLE lanzamientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT,
    marca_codigo TEXT,
    local_codigo TEXT,
    desde INTEGER,
    hasta INTEGER,
    unidades REAL,
    share_pct REAL,
    nota TEXT
);

CREATE TABLE acciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT,
    marca_codigo TEXT,
    local_codigo TEXT,
    desde INTEGER,
    hasta INTEGER,
    ajuste_pct REAL,
    nota TEXT
);

CREATE TABLE pago_especial (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proveedor_codigo TEXT NOT NULL,
    marca_codigo TEXT,
    fecha_desde INTEGER,
    fecha_hasta INTEGER,
    terms TEXT,
    metodo TEXT
);

CREATE TABLE marcas_sin_reposicion (
    marca_codigo TEXT PRIMARY KEY,
    activa INTEGER NOT NULL DEFAULT 0 -- 1 = sin reposición
);

CREATE TABLE presupuesto (
    mes INTEGER NOT NULL,
    rubro_codigo TEXT NOT NULL,
    monto REAL NOT NULL,
    estado TEXT NOT NULL,          -- 'CARGADO' | otros
    PRIMARY KEY (mes, rubro_codigo)
);

-- ============================================================================
-- CORRIDAS Y RESULTADOS
-- ============================================================================

CREATE TABLE corrida (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mes_pmc INTEGER NOT NULL,
    fecha_corte INTEGER NOT NULL,
    hash_params TEXT,
    inicio TEXT NOT NULL DEFAULT (datetime('now')),
    fin TEXT,
    estado TEXT NOT NULL DEFAULT 'ejecutando',  -- 'ejecutando' | 'ok' | 'error'
    nota TEXT
);

-- Fase 0: guardamos los 17 bloques del motor como JSON por fila (orden preserva el orden original).
-- En Fase 3 veremos si conviene tipar los más consultados (PMC, DetalleOC, Alertas).
CREATE TABLE resultado (
    corrida_id INTEGER NOT NULL REFERENCES corrida(id) ON DELETE CASCADE,
    bloque TEXT NOT NULL,          -- 'PMC', 'DetalleOC', 'AjustePMC', 'Alertas', 'Prioritarios', 'BajaRotacion', 'Excedentes', 'ControlForecast', 'CoberturaCalc', 'FMGCalc', 'Despachos', 'IngresosCalc', 'VentaMes', 'VentaFutura', 'VentaLocal', 'Seguimiento', 'Meta'
    orden INTEGER NOT NULL,
    valores_json TEXT NOT NULL,
    PRIMARY KEY (corrida_id, bloque, orden)
);
CREATE INDEX idx_resultado_bloque ON resultado(corrida_id, bloque);
