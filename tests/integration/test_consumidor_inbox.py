"""Pruebas de integración del inbox del consumidor de eventos (M3, M5).

Se ejercita `ConsumidorEventos.procesar` contra PostgreSQL real, sin broker ni dobles: los
manejadores son funciones de verdad que escriben en la misma sesión que el inbox. Lo que se
verifica es la atomicidad de M5: si el manejador falla —sea un fallo transitorio que irá a
reintento o a la DLQ, o un contrato incumplido que irá directo a la DLQ— la transacción se
revierte entera y **no queda fila de inbox ni efecto**, de modo que la reentrega o el
reprocesamiento desde la DLQ vuelven a aplicar el evento.

Aislamiento: `procesar` abre sus propias sesiones desde una fábrica. La fábrica de estos tests
se ata a una conexión con una transacción externa y `join_transaction_mode="create_savepoint"`,
igual que la fixture `cliente` del conftest; al terminar se revierte la transacción externa y
la base queda como estaba. Los ids son únicos (uuid4): no se asume una base vacía.
"""

import json
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from plan_nutricional.domain.model import (
    DuracionPlan,
    NecesidadNutricional,
    PlanNutricional,
    RecomendacionNutricional,
)
from plan_nutricional.infrastructure.correlacion import actual

from plan_nutricional.infrastructure.messaging.consumidor import (
    ConsumidorEventos,
    Decision,
    MensajeInvalidoError,
    decidir,
)
from plan_nutricional.infrastructure.messaging.manejadores import servicio_contratado
from plan_nutricional.infrastructure.persistence.orm_models import (
    AsesoramientoHabilitadoORM,
    EventoProcesadoORM,
    OutboxORM,
)
from plan_nutricional.infrastructure.persistence.plan_repository_impl import (
    PlanNutricionalRepositoryImpl,
)

pytestmark = pytest.mark.integration

ROUTING_KEY = "contrato.cancelado"


@pytest_asyncio.fixture
async def fabrica_sesion(motor_test):
    """Sesiones atadas a una transacción externa que se revierte al terminar el test."""
    conexion = await motor_test.connect()
    transaccion = await conexion.begin()
    try:
        yield async_sessionmaker(
            bind=conexion,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
    finally:
        await transaccion.rollback()
        await conexion.close()


async def _efecto_y_fallo_transitorio(session, payload):
    # El efecto se escribe en la sesión del inbox y después el manejador falla.
    session.add(
        EventoProcesadoORM(message_id=payload["efecto"], routing_key="efecto.de.prueba")
    )
    await session.flush()
    raise ConnectionError("dependencia caída")


async def _efecto_y_contrato_incumplido(session, payload):
    session.add(
        EventoProcesadoORM(message_id=payload["efecto"], routing_key="efecto.de.prueba")
    )
    await session.flush()
    return payload["campo_que_no_existe"]


async def _efecto_correcto(session, payload):
    session.add(
        EventoProcesadoORM(message_id=payload["efecto"], routing_key="efecto.de.prueba")
    )


def _consumidor(fabrica, manejadores) -> ConsumidorEventos:
    return ConsumidorEventos(
        fabrica,
        "amqp://sin-broker",
        "nurtricenter.events",
        "ms-plan-nutricional.eventos",
        manejadores,
    )


async def _fila(fabrica, clase, clave):
    async with fabrica() as session:
        return await session.get(clase, clave)


async def test_procesar_con_fallo_transitorio_del_manejador_no_deja_inbox_ni_efecto(
    fabrica_sesion,
):
    # Arrange
    message_id, efecto = f"it-{uuid4()}", f"it-efecto-{uuid4()}"
    cuerpo = json.dumps({"efecto": efecto}).encode()
    consumidor = _consumidor(fabrica_sesion, {ROUTING_KEY: _efecto_y_fallo_transitorio})

    # Act
    with pytest.raises(ConnectionError):
        await consumidor.procesar(ROUTING_KEY, cuerpo, message_id)

    # Assert — se revirtió todo: la reentrega podrá aplicarlo
    assert await _fila(fabrica_sesion, EventoProcesadoORM, message_id) is None
    assert await _fila(fabrica_sesion, EventoProcesadoORM, efecto) is None


async def test_procesar_con_contrato_incumplido_no_deja_inbox_ni_efecto(fabrica_sesion):
    # Arrange
    message_id, efecto = f"it-{uuid4()}", f"it-efecto-{uuid4()}"
    cuerpo = json.dumps({"efecto": efecto}).encode()
    consumidor = _consumidor(
        fabrica_sesion, {ROUTING_KEY: _efecto_y_contrato_incumplido}
    )

    # Act
    with pytest.raises(MensajeInvalidoError):
        await consumidor.procesar(ROUTING_KEY, cuerpo, message_id)

    # Assert
    assert await _fila(fabrica_sesion, EventoProcesadoORM, message_id) is None
    assert await _fila(fabrica_sesion, EventoProcesadoORM, efecto) is None


async def test_procesar_con_manejador_correcto_guarda_inbox_y_efecto_juntos(
    fabrica_sesion,
):
    # Arrange
    message_id, efecto = f"it-{uuid4()}", f"it-efecto-{uuid4()}"
    cuerpo = json.dumps({"efecto": efecto}).encode()
    consumidor = _consumidor(fabrica_sesion, {ROUTING_KEY: _efecto_correcto})

    # Act
    aplicado = await consumidor.procesar(ROUTING_KEY, cuerpo, message_id)

    # Assert
    assert aplicado is True
    assert (
        await _fila(fabrica_sesion, EventoProcesadoORM, message_id)
    ).routing_key == ROUTING_KEY
    assert await _fila(fabrica_sesion, EventoProcesadoORM, efecto) is not None


async def test_procesar_mensaje_ya_registrado_en_inbox_devuelve_false_sin_reaplicar(
    fabrica_sesion,
):
    # Arrange
    message_id = f"it-{uuid4()}"
    consumidor = _consumidor(fabrica_sesion, {ROUTING_KEY: _efecto_correcto})
    await consumidor.procesar(
        ROUTING_KEY, json.dumps({"efecto": f"it-efecto-{uuid4()}"}).encode(), message_id
    )
    segundo_efecto = f"it-efecto-{uuid4()}"

    # Act
    aplicado = await consumidor.procesar(
        ROUTING_KEY, json.dumps({"efecto": segundo_efecto}).encode(), message_id
    )

    # Assert
    assert aplicado is False
    assert await _fila(fabrica_sesion, EventoProcesadoORM, segundo_efecto) is None


async def test_servicio_contratado_sin_paciente_id_no_deja_asesoramiento_ni_inbox(
    fabrica_sesion,
):
    """Con el manejador real: el contrato se valida antes de escribir la réplica."""
    # Arrange
    contrato_id, message_id = uuid4(), f"it-{uuid4()}"
    cuerpo = json.dumps(
        {
            "contratoId": str(contrato_id),
            "tipoServicio": "ASESORAMIENTO",
            "fechaInicio": "2026-01-01",
        }
    ).encode()
    consumidor = _consumidor(
        fabrica_sesion, {"servicio.contratado": servicio_contratado}
    )

    # Act
    with pytest.raises(MensajeInvalidoError):
        await consumidor.procesar("servicio.contratado", cuerpo, message_id)

    # Assert
    assert await _fila(fabrica_sesion, AsesoramientoHabilitadoORM, contrato_id) is None
    assert await _fila(fabrica_sesion, EventoProcesadoORM, message_id) is None


async def test_servicio_contratado_con_paciente_id_en_ceros_va_a_la_dlq_sin_asesoramiento_ni_inbox(
    fabrica_sesion,
):
    """D6, M3: un id en ceros viola el contrato y no deja réplica ni inbox."""
    # Arrange
    contrato_id, message_id = uuid4(), f"it-{uuid4()}"
    cuerpo = json.dumps(
        {
            "contratoId": str(contrato_id),
            "pacienteId": "00000000-0000-0000-0000-000000000000",
            "tipoServicio": "ASESORAMIENTO",
            "fechaInicio": "2026-01-01",
        }
    ).encode()
    consumidor = _consumidor(
        fabrica_sesion, {"servicio.contratado": servicio_contratado}
    )

    # Act
    with pytest.raises(MensajeInvalidoError) as error:
        await consumidor.procesar("servicio.contratado", cuerpo, message_id)

    # Assert
    assert decidir(error.value, redelivered=False) is Decision.AL_DEAD_LETTER
    assert await _fila(fabrica_sesion, AsesoramientoHabilitadoORM, contrato_id) is None
    assert await _fila(fabrica_sesion, EventoProcesadoORM, message_id) is None


async def test_servicio_contratado_valido_guarda_asesoramiento_e_inbox_juntos(
    fabrica_sesion,
):
    # Arrange
    contrato_id, paciente_id, message_id = uuid4(), uuid4(), f"it-{uuid4()}"
    cuerpo = json.dumps(
        {
            "contratoId": str(contrato_id),
            "pacienteId": str(paciente_id),
            "tipoServicio": "ASESORAMIENTO",
            "fechaInicio": "2026-01-01",
        }
    ).encode()
    consumidor = _consumidor(
        fabrica_sesion, {"servicio.contratado": servicio_contratado}
    )

    # Act
    aplicado = await consumidor.procesar("servicio.contratado", cuerpo, message_id)

    # Assert
    assert aplicado is True
    asesoramiento = await _fila(fabrica_sesion, AsesoramientoHabilitadoORM, contrato_id)
    assert asesoramiento.paciente_id == UUID(str(paciente_id))
    assert asesoramiento.activo is True
    assert await _fila(fabrica_sesion, EventoProcesadoORM, message_id) is not None


# ---------------------------------------------------------------------------
# H3 (R-13) — el correlation_id del mensaje es el contexto del manejador
# ---------------------------------------------------------------------------


def _plan_de_prueba() -> PlanNutricional:
    return PlanNutricional.crear(
        paciente_id=uuid4(),
        fecha_inicio=date(2026, 1, 1),
        duracion=DuracionPlan(dias=15),
        necesidad=NecesidadNutricional(
            calorias=Decimal("2000"),
            proteinas=Decimal("100"),
            grasas=Decimal("70"),
            carbohidratos=Decimal("250"),
        ),
        recomendacion=RecomendacionNutricional(texto="Dieta hipocalórica"),
    )


async def test_procesar_con_correlation_id_la_fila_de_outbox_que_escribe_el_manejador_lo_hereda(
    fabrica_sesion,
):
    # Arrange — un manejador que emite un evento a través del repositorio real
    plan = _plan_de_prueba()

    async def _emite_un_evento(session, payload):
        await PlanNutricionalRepositoryImpl(session).guardar(plan)

    consumidor = _consumidor(fabrica_sesion, {ROUTING_KEY: _emite_un_evento})

    # Act
    await consumidor.procesar(
        ROUTING_KEY, b"{}", f"it-{uuid4()}", correlation_id="pedido-consumido"
    )

    # Assert
    async with fabrica_sesion() as session:
        fila = (
            await session.execute(
                select(OutboxORM).where(
                    OutboxORM.payload["plan_id"].astext == str(plan.id)
                )
            )
        ).scalar_one()
    assert fila.correlation_id == "pedido-consumido"


@pytest.mark.parametrize(
    "correlation_id", [None, "no vale"], ids=["ausente", "invalido"]
)
async def test_procesar_sin_correlation_id_valido_usa_el_message_id_como_contexto(
    fabrica_sesion, correlation_id
):
    # Arrange
    message_id = f"it-{uuid4()}"
    visto = {}

    async def _anota_el_contexto(session, payload):
        visto["contexto"] = actual()

    consumidor = _consumidor(fabrica_sesion, {ROUTING_KEY: _anota_el_contexto})

    # Act
    await consumidor.procesar(
        ROUTING_KEY, b"{}", message_id, correlation_id=correlation_id
    )

    # Assert
    assert visto == {"contexto": message_id}
    assert actual() is None
