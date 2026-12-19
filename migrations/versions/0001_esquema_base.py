"""esquema base

Revision ID: 0001_esquema_base
Revises:

El esquema más antiguo conocido (initdb.d de e1ec77e); 0002 a 0004 lo llevan al actual.
Idempotente: sobre un volumen creado antes de Alembic solo agrega lo que falta.
Ejecuta migrations/sql/0001_esquema_base.sql, congelado: un cambio de esquema es una revisión nueva.
"""

from pathlib import Path

from alembic import op
from sqlalchemy.util import await_only

revision = "0001_esquema_base"
down_revision = None
branch_labels = None
depends_on = None

_SQL = Path(__file__).resolve().parents[1] / "sql" / "0001_esquema_base.sql"


def upgrade() -> None:
    # asyncpg ejecuta un script de varias sentencias solo sin preparar: se usa la conexión del
    # driver, dentro de la misma transacción de Alembic.
    await_only(
        op.get_bind().connection.driver_connection.execute(
            _SQL.read_text(encoding="utf-8")
        )
    )


def downgrade() -> None:
    raise NotImplementedError(
        "Las migraciones de ms-plan-nutricional son solo hacia adelante."
    )
