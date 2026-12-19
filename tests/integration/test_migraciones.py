"""Esquema gestionado por Alembic (R-15) contra PostgreSQL real.

Antes, el esquema solo lo creaba `docker-entrypoint-initdb.d`, que PostgreSQL ejecuta con el
volumen vacío: con un volumen anterior faltaban columnas y tablas. Ahora lo aplica
`alembic upgrade head` (servicio `plan_nutricional_migrate` del compose).

Aislamiento: cada test migra uno o dos esquemas temporales (`search_path`) dentro de una
transacción que se revierte al final. El DDL de PostgreSQL es transaccional, así que no queda
nada en la base de desarrollo. Alembic recibe esa conexión por `config.attributes`.
"""

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.util import await_only

pytestmark = pytest.mark.integration

_RAIZ = Path(__file__).resolve().parents[2]
_DATOS = Path(__file__).parent / "datos"
# Volumen más antiguo conocido (initdb de e1ec77e) y volumen del último initdb antes de Alembic.
_VOLUMEN_2026_10 = _DATOS / "esquema_volumen_2026_10.sql"
_VOLUMEN_2026_12 = _DATOS / "esquema_volumen_2026_12.sql"
# Revisiones posteriores al último initdb: el esquema esperado es el del initdb más estas columnas
# (los volcados de `datos/` son volúmenes reales y no se editan).
_COLUMNAS_POSTERIORES_AL_INITDB = {
    ("outbox", "correlation_id", "character varying", "YES", None),  # 0005 (R-13, H3)
}
_VERSION_HEAD = "0005_outbox_correlation_id"


def _upgrade_head(conexion: Connection, esquema: str) -> None:
    conexion.execute(text(f'SET LOCAL search_path TO "{esquema}"'))
    configuracion = Config(str(_RAIZ / "alembic.ini"))
    configuracion.attributes["connection"] = conexion
    command.upgrade(configuracion, "head")


def _ejecutar_script(conexion: Connection, script: str) -> None:
    # asyncpg ejecuta un script de varias sentencias solo sin parámetros y sin preparar.
    await_only(conexion.connection.driver_connection.execute(script))


def _crear_esquema(conexion: Connection) -> str:
    esquema = f"migracion_{uuid4().hex[:12]}"
    conexion.execute(text(f'CREATE SCHEMA "{esquema}"'))
    return esquema


def _columnas(conexion: Connection, esquema: str) -> set[tuple]:
    filas = conexion.execute(
        text(
            "SELECT table_name, column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns "
            "WHERE table_schema = :esquema AND table_name <> 'alembic_version'"
        ),
        {"esquema": esquema},
    )
    return {tuple(fila) for fila in filas}


def _indices(conexion: Connection, esquema: str) -> set[tuple]:
    # indexdef incluye el nombre del esquema: se quita para comparar dos esquemas.
    filas = conexion.execute(
        text(
            "SELECT indexname, replace(indexdef, :prefijo, '') FROM pg_indexes "
            "WHERE schemaname = :esquema AND tablename <> 'alembic_version'"
        ),
        {"esquema": esquema, "prefijo": f"{esquema}."},
    )
    return {tuple(fila) for fila in filas}


def _version(conexion: Connection, esquema: str) -> list[str]:
    return list(
        conexion.execute(
            text(f'SELECT version_num FROM "{esquema}".alembic_version')
        ).scalars()
    )


@pytest.fixture
async def conexion_revertible(motor_test):
    """Conexión con una transacción abierta que se revierte siempre al terminar."""
    conexion = await motor_test.connect()
    transaccion = await conexion.begin()
    try:
        yield conexion
    finally:
        await transaccion.rollback()
        await conexion.close()


async def test_upgrade_head_en_un_esquema_vacio_crea_las_tablas_que_usa_la_aplicacion(
    conexion_revertible,
):
    # Arrange
    def _migrar(conexion: Connection) -> set[tuple[str, str]]:
        esquema = _crear_esquema(conexion)
        _upgrade_head(conexion, esquema)
        return {(tabla, columna) for tabla, columna, *_ in _columnas(conexion, esquema)}

    # Act
    columnas = await conexion_revertible.run_sync(_migrar)

    # Assert
    assert ("outbox", "fallido_en") in columnas
    assert ("outbox", "correlation_id") in columnas
    assert ("eventos_procesados", "message_id") in columnas
    assert ("asesoramientos_habilitados", "contrato_id") in columnas
    assert ("planes_nutricionales", "fecha_creacion") in columnas
    assert ("plantillas_planes", "fecha_modificacion") in columnas


def _esquema_desde_script(conexion: Connection, script: Path) -> str:
    esquema = _crear_esquema(conexion)
    conexion.execute(text(f'SET LOCAL search_path TO "{esquema}"'))
    _ejecutar_script(conexion, script.read_text(encoding="utf-8"))
    return esquema


def _forma(conexion: Connection, esquema: str) -> tuple:
    return _columnas(conexion, esquema), _indices(conexion, esquema)


def _forma_esperada(conexion: Connection, esquema_del_initdb: str) -> tuple:
    columnas, indices = _forma(conexion, esquema_del_initdb)
    return columnas | _COLUMNAS_POSTERIORES_AL_INITDB, indices


async def test_upgrade_head_en_una_base_vacia_deja_el_esquema_del_ultimo_initdb_mas_las_revisiones_posteriores(
    conexion_revertible,
):
    # Arrange
    def _migrar(conexion: Connection) -> tuple:
        referencia = _esquema_desde_script(conexion, _VOLUMEN_2026_12)
        vacio = _crear_esquema(conexion)

        # Act
        _upgrade_head(conexion, vacio)

        return _forma_esperada(conexion, referencia), _forma(conexion, vacio)

    esperado, migrado = await conexion_revertible.run_sync(_migrar)

    # Assert
    assert migrado == esperado


@pytest.mark.parametrize(
    "volumen", [_VOLUMEN_2026_10, _VOLUMEN_2026_12], ids=["octubre", "diciembre"]
)
async def test_upgrade_head_sobre_un_volumen_anterior_a_alembic_deja_el_esquema_del_ultimo_initdb_mas_las_revisiones_posteriores(
    conexion_revertible, volumen
):
    # Arrange
    def _migrar(conexion: Connection) -> tuple:
        referencia = _esquema_desde_script(conexion, _VOLUMEN_2026_12)
        anterior = _esquema_desde_script(conexion, volumen)

        # Act
        _upgrade_head(conexion, anterior)

        return (
            _forma_esperada(conexion, referencia),
            _forma(conexion, anterior),
            _version(conexion, anterior),
        )

    esperado, migrado, version = await conexion_revertible.run_sync(_migrar)

    # Assert
    assert migrado == esperado
    assert version == [_VERSION_HEAD]


async def test_upgrade_head_repetido_no_cambia_el_esquema_ni_la_version(
    conexion_revertible,
):
    # Arrange
    def _migrar_dos_veces(conexion: Connection) -> tuple:
        esquema = _crear_esquema(conexion)
        _upgrade_head(conexion, esquema)
        antes = (_columnas(conexion, esquema), _version(conexion, esquema))

        # Act
        _upgrade_head(conexion, esquema)

        return antes, (_columnas(conexion, esquema), _version(conexion, esquema))

    antes, despues = await conexion_revertible.run_sync(_migrar_dos_veces)

    # Assert
    assert despues == antes
