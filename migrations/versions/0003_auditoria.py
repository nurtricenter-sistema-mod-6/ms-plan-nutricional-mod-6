"""fechas de auditoría (D8)

Revision ID: 0003_auditoria
Revises: 0002_mensajeria

fecha_creacion y fecha_modificacion en las tres raíces, rellenadas desde created_at/updated_at.
Ejecuta migrations/sql/0003_auditoria.sql, congelado: un cambio de esquema es una revisión nueva.
"""

from pathlib import Path

from alembic import op
from sqlalchemy.util import await_only

revision = "0003_auditoria"
down_revision = "0002_mensajeria"
branch_labels = None
depends_on = None

_SQL = Path(__file__).resolve().parents[1] / "sql" / "0003_auditoria.sql"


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
