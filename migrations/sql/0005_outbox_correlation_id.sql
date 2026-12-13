-- Outbox: id de correlación (H3, R-13). Cada fila nueva guarda el del contexto que la escribió y
-- el relay lo publica como propiedad AMQP correlation_id. Las filas anteriores quedan en NULL y
-- salen con su message_id.
-- Idempotente: se puede correr sobre una BD existente sin borrar el volumen.
-- La aplica la revisión 0005_outbox_correlation_id de Alembic.

ALTER TABLE outbox ADD COLUMN IF NOT EXISTS correlation_id VARCHAR(64);
