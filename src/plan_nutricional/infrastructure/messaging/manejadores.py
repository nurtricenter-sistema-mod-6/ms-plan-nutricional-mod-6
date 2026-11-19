"""Reacciones de BC2 a los eventos de ms-contratos-facturacion (ver docx, sección 5.1).

- servicio.contratado (tipoServicio = ASESORAMIENTO): habilita el asesoramiento del paciente.
- contrato.cancelado: revoca el asesoramiento de ese contrato.

Por ahora solo se lleva la réplica local; la creación de planes no se bloquea con ella.

Un payload que viola el contrato (id ausente, mal formado o en ceros, `fechaInicio` ausente o
inválida) lanza `ValueError` antes de tocar la base: el consumidor lo manda a la DLQ (D6, M3, INC-35).
"""
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from plan_nutricional.infrastructure.messaging.consumidor import Manejador, campo, uuid_requerido
from plan_nutricional.infrastructure.persistence.orm_models import AsesoramientoHabilitadoORM

_ASESORAMIENTO = "ASESORAMIENTO"


def _fecha_requerida(payload: dict, *nombres: str) -> date:
    valor = next((payload[nombre] for nombre in nombres if nombre in payload), None)
    if not isinstance(valor, str) or not valor:
        raise ValueError(f"{nombres[0]} es obligatorio")
    try:
        return date.fromisoformat(valor[:10])
    except ValueError as error:
        raise ValueError(f"{nombres[0]} no es una fecha válida") from error


async def servicio_contratado(session: AsyncSession, payload: dict) -> None:
    if campo(payload, "tipoServicio", "tipo_servicio") != _ASESORAMIENTO:
        return
    # Todo el contrato se valida antes de tocar la sesión (INC-35).
    contrato_id = uuid_requerido(payload, "contratoId", "contrato_id")
    paciente_id = uuid_requerido(payload, "pacienteId", "paciente_id")
    fecha_inicio = _fecha_requerida(payload, "fechaInicio", "fecha_inicio")
    asesoramiento = await session.get(AsesoramientoHabilitadoORM, contrato_id)
    if asesoramiento is None:
        asesoramiento = AsesoramientoHabilitadoORM(contrato_id=contrato_id)
        session.add(asesoramiento)
    asesoramiento.paciente_id = paciente_id
    asesoramiento.fecha_inicio = fecha_inicio
    asesoramiento.activo = True


async def contrato_cancelado(session: AsyncSession, payload: dict) -> None:
    contrato_id = uuid_requerido(payload, "contratoId", "contrato_id")
    asesoramiento = await session.get(AsesoramientoHabilitadoORM, contrato_id)
    if asesoramiento is not None:
        asesoramiento.activo = False


MANEJADORES: dict[str, Manejador] = {
    "servicio.contratado": servicio_contratado,
    "contrato.cancelado": contrato_cancelado,
}
