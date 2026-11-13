-- S23 (decisión D6): fechas de auditoría en las tres raíces de agregado.
-- Aditivo e idempotente: agrega columnas, las rellena desde created_at / updated_at y conserva
-- las columnas viejas. No borra ni cambia datos existentes.
--   docker exec -i plan_nutricional_db psql -U postgres -d db_plan_nutricional < migraciones/002_auditoria.sql
--
-- Las fija la aplicación (before_flush de infrastructure/persistence/auditoria.py, reloj de
-- America/La_Paz). Se guardan como instante (timestamptz) y la API las devuelve con -04:00.
-- Los hijos (plan_dias, tiempos_comida, recetas, plantilla_*) no llevan columnas propias:
-- un cambio en ellos mueve la fecha_modificacion de la raíz dueña.

BEGIN;

ALTER TABLE planes_nutricionales ADD COLUMN IF NOT EXISTS fecha_creacion     TIMESTAMPTZ;
ALTER TABLE planes_nutricionales ADD COLUMN IF NOT EXISTS fecha_modificacion TIMESTAMPTZ;
UPDATE planes_nutricionales SET fecha_creacion = created_at WHERE fecha_creacion IS NULL;
UPDATE planes_nutricionales SET fecha_modificacion = updated_at WHERE fecha_modificacion IS NULL;
ALTER TABLE planes_nutricionales ALTER COLUMN fecha_creacion SET NOT NULL;
ALTER TABLE planes_nutricionales ALTER COLUMN fecha_modificacion SET NOT NULL;

ALTER TABLE catalogo_recetas ADD COLUMN IF NOT EXISTS fecha_creacion     TIMESTAMPTZ;
ALTER TABLE catalogo_recetas ADD COLUMN IF NOT EXISTS fecha_modificacion TIMESTAMPTZ;
UPDATE catalogo_recetas SET fecha_creacion = created_at WHERE fecha_creacion IS NULL;
UPDATE catalogo_recetas SET fecha_modificacion = updated_at WHERE fecha_modificacion IS NULL;
ALTER TABLE catalogo_recetas ALTER COLUMN fecha_creacion SET NOT NULL;
ALTER TABLE catalogo_recetas ALTER COLUMN fecha_modificacion SET NOT NULL;

ALTER TABLE plantillas_planes ADD COLUMN IF NOT EXISTS fecha_creacion     TIMESTAMPTZ;
ALTER TABLE plantillas_planes ADD COLUMN IF NOT EXISTS fecha_modificacion TIMESTAMPTZ;
UPDATE plantillas_planes SET fecha_creacion = created_at WHERE fecha_creacion IS NULL;
UPDATE plantillas_planes SET fecha_modificacion = updated_at WHERE fecha_modificacion IS NULL;
ALTER TABLE plantillas_planes ALTER COLUMN fecha_creacion SET NOT NULL;
ALTER TABLE plantillas_planes ALTER COLUMN fecha_modificacion SET NOT NULL;

COMMIT;
