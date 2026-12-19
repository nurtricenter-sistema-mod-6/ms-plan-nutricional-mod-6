"""Transactional Outbox (M4, K4) contra PostgreSQL real.

Un comando HTTP que cambia el plan escribe, en la MISMA transacción que el agregado, una fila
en `outbox` con la routing key del catálogo (`ESTADO-IMPLEMENTACION.md` §5) y sin
`publicado_en`: el relay la publicará después. Si el comando se rechaza, no queda fila.

Las filas se leen con la fixture `fabrica_sesion`, que comparte la transacción externa del
`cliente`: se ve lo que escribieron las peticiones y al terminar todo se revierte. La base no
se asume vacía: las consultas se acotan al `paciente_id` generado en cada test.

El relay (publicar, marcar `publicado_en` y el tope de intentos) se prueba en
`test_outbox_relay.py`, con un exchange falso: la suite no tiene un broker propio.
"""

import pytest
from sqlalchemy import func, select

from plan_nutricional.infrastructure.persistence.orm_models import (
    OutboxORM,
    PlanNutricionalORM,
)
from tests.integration.test_planes_api_flujo_correcto import cuerpo_plan

pytestmark = pytest.mark.integration


async def _filas_de_outbox_del_paciente(
    fabrica_sesion, paciente_id: str
) -> list[OutboxORM]:
    async with fabrica_sesion() as session:
        consulta = select(OutboxORM).where(
            OutboxORM.payload["paciente_id"].astext == paciente_id
        )
        return list((await session.execute(consulta)).scalars())


async def _contar_filas_de_outbox(fabrica_sesion) -> int:
    async with fabrica_sesion() as session:
        return (
            await session.execute(select(func.count()).select_from(OutboxORM))
        ).scalar_one()


async def test_crear_plan_persiste_el_plan_y_una_fila_de_outbox_pendiente(
    cliente, fabrica_sesion, paciente_asesorado
):
    # Arrange
    paciente_id = await paciente_asesorado()

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo_plan(paciente_id))

    # Assert — el agregado está en la base
    assert respuesta.status_code == 200
    plan_id = respuesta.json()["id"]
    async with fabrica_sesion() as session:
        plan = await session.get(PlanNutricionalORM, plan_id)
    assert plan is not None
    assert str(plan.paciente_id) == paciente_id

    # Assert — y su evento, una sola fila pendiente con el contrato del catálogo
    [fila] = await _filas_de_outbox_del_paciente(fabrica_sesion, paciente_id)
    assert fila.tipo == "PlanNutricionalCreado"
    assert fila.routing_key == "plan_nutricional.creado"
    assert fila.payload["plan_id"] == plan_id
    assert fila.payload["paciente_id"] == paciente_id
    assert fila.payload["duracion_dias"] == 15
    assert fila.publicado_en is None
    assert fila.intentos == 0


async def test_crear_plan_rechazado_por_una_regla_no_escribe_en_el_outbox(
    cliente, fabrica_sesion, paciente_asesorado
):
    # Arrange
    paciente_id = await paciente_asesorado()
    filas_antes = await _contar_filas_de_outbox(fabrica_sesion)

    # Act
    respuesta = await cliente.post(
        "/planes", json=cuerpo_plan(paciente_id, duracion_dias=20)
    )

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "VALOR_INVALIDO"
    assert await _contar_filas_de_outbox(fabrica_sesion) == filas_antes
    assert await _filas_de_outbox_del_paciente(fabrica_sesion, paciente_id) == []


async def test_crear_plan_que_la_base_rechaza_al_guardar_descarta_tambien_su_fila_de_outbox(
    cliente,
    fabrica_sesion,
    paciente_asesorado,
):
    """El repositorio ya añadió la fila de outbox a la sesión cuando PostgreSQL rechaza el plan
    (texto con NUL) en el `flush`: el rollback de la petición debe llevarse las dos cosas."""
    # Arrange
    paciente_id = await paciente_asesorado()
    filas_antes = await _contar_filas_de_outbox(fabrica_sesion)
    cuerpo = {**cuerpo_plan(paciente_id), "recomendacionTexto": "a\u0000b"}

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo)

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "DATO_FUERA_DE_RANGO"
    assert await _contar_filas_de_outbox(fabrica_sesion) == filas_antes
    assert await _filas_de_outbox_del_paciente(fabrica_sesion, paciente_id) == []
