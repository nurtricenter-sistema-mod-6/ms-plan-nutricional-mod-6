"""mensajería

Revision ID: 0002_mensajeria
Revises: 0001_esquema_base

Outbox, inbox (eventos_procesados) y réplica asesoramientos_habilitados (M4, M5).
Idempotente: el esquema de 0001 ya trae parte de estas tablas.
Ejecuta migrations/sql/0002_mensajeria.sql, congelado: un cambio de esquema es una revisión nueva.
"""

from pathlib import Path

from alembic import op
from sqlalchemy.util import await_only

revision = "0002_mensajeria"
down_revision = "0001_esquema_base"
branch_labels = None
depends_on = None

_SQL = Path(__file__).resolve().parents[1] / "sql" / "0002_mensajeria.sql"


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
