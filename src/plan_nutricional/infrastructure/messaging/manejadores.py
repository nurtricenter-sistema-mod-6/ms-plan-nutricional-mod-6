"""Reacciones de BC2 a los eventos de ms-contratos-facturacion (ver docx, sección 5.1).

- servicio.contratado (tipoServicio = ASESORAMIENTO): habilita el asesoramiento del paciente.
- contrato.cancelado: revoca el asesoramiento de ese contrato.

La réplica `asesoramientos_habilitados` la lee la creación de planes: sin un asesoramiento
habilitado del paciente no se crea un plan (I-P8, R-4). `contrato.completado` no la revoca: el
ASESORAMIENTO dura un día en ms-contratos y el plan es su producto.

La cancelación es terminal y no depende del orden de llegada (M3 reencola un fallo transitorio, así
que `contrato.cancelado` puede procesarse antes que su `servicio.contratado`): si llega primero, deja
la fila del contrato con `activo = false`, y un `servicio.contratado` posterior no la reactiva.

Un payload que viola el contrato (id ausente, mal formado o en ceros, `fechaInicio` ausente o
inválida) lanza `ValueError` antes de tocar la base: el consumidor lo manda a la DLQ (D6, M3).
"""

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from plan_nutricional.infrastructure.messaging.consumidor import (
    Manejador,
    campo,
    uuid_requerido,
)
from plan_nutricional.infrastructure.persistence.orm_models import (
    AsesoramientoHabilitadoORM,
)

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
    # Todo el contrato se valida antes de tocar la sesión.
    contrato_id = uuid_requerido(payload, "contratoId", "contrato_id")
    paciente_id = uuid_requerido(payload, "pacienteId", "paciente_id")
    fecha_inicio = _fecha_requerida(payload, "fechaInicio", "fecha_inicio")
    asesoramiento = await session.get(AsesoramientoHabilitadoORM, contrato_id)
    if asesoramiento is None:
        session.add(
            AsesoramientoHabilitadoORM(
                contrato_id=contrato_id,
                paciente_id=paciente_id,
                fecha_inicio=fecha_inicio,
                activo=True,
            )
        )
    elif asesoramiento.activo:
        # Reentrega con otro message_id: repetible.
        asesoramiento.paciente_id = paciente_id
        asesoramiento.fecha_inicio = fecha_inicio
    # Una fila inactiva es un contrato cancelado: no se reactiva.


async def contrato_cancelado(session: AsyncSession, payload: dict) -> None:
    contrato_id = uuid_requerido(payload, "contratoId", "contrato_id")
    # Sin tipoServicio solo se desactiva una fila que ya exista (no hay con qué decidir la marca).
    es_asesoramiento = (
        payload.get("tipoServicio") or payload.get("tipo_servicio")
    ) == _ASESORAMIENTO
    # La marca de cancelación necesita el paciente: se valida antes de tocar la sesión (D6).
    paciente_id = (
        uuid_requerido(payload, "pacienteId", "paciente_id")
        if es_asesoramiento
        else None
    )
    asesoramiento = await session.get(AsesoramientoHabilitadoORM, contrato_id)
    if asesoramiento is not None:
        asesoramiento.activo = False
    elif es_asesoramiento:
        # Llegó antes que su servicio.contratado: la marca impide que este lo habilite después.
        session.add(
            AsesoramientoHabilitadoORM(
                contrato_id=contrato_id, paciente_id=paciente_id, activo=False
            )
        )


MANEJADORES: dict[str, Manejador] = {
    "servicio.contratado": servicio_contratado,
    "contrato.cancelado": contrato_cancelado,
}
