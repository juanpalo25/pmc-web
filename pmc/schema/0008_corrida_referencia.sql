-- Marca una corrida como "Referencia" para compararla con otras.
-- Un usuario puede marcar varias; la comparación se hace eligiéndolas desde la app.
ALTER TABLE corrida ADD COLUMN es_referencia INTEGER NOT NULL DEFAULT 0;
