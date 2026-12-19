"""outbox: tope de intentos

Revision ID: 0004_outbox_fallido
Revises: 0003_auditoria

outbox.fallido_en y el índice de pendientes que excluye las filas apartadas (M4).
Ejecuta migrations/sql/0004_outbox_fallido.sql, congelado: un cambio de esquema es una revisión nueva.
"""

from pathlib import Path

from alembic import op
from sqlalchemy.util import await_only

revision = "0004_outbox_fallido"
down_revision = "0003_auditoria"
branch_labels = None
depends_on = None

_SQL = Path(__file__).resolve().parents[1] / "sql" / "0004_outbox_fallido.sql"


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
