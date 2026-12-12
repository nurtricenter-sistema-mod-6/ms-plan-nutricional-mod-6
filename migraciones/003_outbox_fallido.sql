-- Outbox: tope de intentos del relay. Una fila que falla TOPE_INTENTOS veces con el broker
-- disponible se marca fallido_en y deja de bloquear a las que vienen detrás.
-- Idempotente: se puede correr sobre una BD existente sin borrar el volumen.
--   docker exec -i plan_nutricional_db psql -U postgres -d db_plan_nutricional < migraciones/003_outbox_fallido.sql

ALTER TABLE outbox ADD COLUMN IF NOT EXISTS fallido_en TIMESTAMPTZ;

-- El índice parcial pasa a excluir también las filas apartadas.
DROP INDEX IF EXISTS ix_outbox_pendientes;
CREATE INDEX ix_outbox_pendientes ON outbox (ocurrido_en)
    WHERE publicado_en IS NULL AND fallido_en IS NULL;
