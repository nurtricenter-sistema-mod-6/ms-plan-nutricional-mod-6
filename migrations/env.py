"""Entorno de Alembic de ms-plan-nutricional (R-15).

La URL sale de `settings.database_url` (variable DATABASE_URL) salvo que quien invoca ya la haya
fijado. Si recibe una conexión en `config.attributes["connection"]` (los tests de migración), la
usa tal cual, dentro de la transacción que ya trae abierta.

Las revisiones ejecutan SQL escrito a mano (`migrations/sql/`), no autogenerado: no hay
`target_metadata`.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from plan_nutricional.infrastructure.config.settings import settings

config = context.config

if not config.get_main_option("sqlalchemy.url"):
    config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None and "connection" not in config.attributes:
    fileConfig(config.config_file_name)


def run_migrations_offline() -> None:
    context.configure(url=config.get_main_option("sqlalchemy.url"), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    conexion = config.attributes.get("connection")
    if conexion is not None:
        do_run_migrations(conexion)
    else:
        asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
