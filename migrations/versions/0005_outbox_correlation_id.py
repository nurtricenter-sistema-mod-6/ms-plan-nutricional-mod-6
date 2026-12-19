"""outbox: correlation_id

Revision ID: 0005_outbox_correlation_id
Revises: 0004_outbox_fallido

outbox.correlation_id, el id de correlación que el relay publica como propiedad AMQP (H3, R-13).
Ejecuta migrations/sql/0005_outbox_correlation_id.sql, congelado: un cambio de esquema es una revisión nueva.
"""

from pathlib import Path

from alembic import op
from sqlalchemy.util import await_only

revision = "0005_outbox_correlation_id"
down_revision = "0004_outbox_fallido"
branch_labels = None
depends_on = None

_SQL = Path(__file__).resolve().parents[1] / "sql" / "0005_outbox_correlation_id.sql"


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
