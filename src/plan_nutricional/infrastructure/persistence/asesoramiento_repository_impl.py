from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from plan_nutricional.domain.repositories import AsesoramientoRepository
from plan_nutricional.infrastructure.persistence.orm_models import (
    AsesoramientoHabilitadoORM,
)


class AsesoramientoRepositoryImpl(AsesoramientoRepository):
    """Lee la réplica `asesoramientos_habilitados` que mantiene el consumidor de eventos."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def tiene_asesoramiento_habilitado(self, paciente_id: UUID) -> bool:
        consulta = select(
            exists().where(
                AsesoramientoHabilitadoORM.paciente_id == paciente_id,
                AsesoramientoHabilitadoORM.activo.is_(True),
            )
        )
        return bool(await self._session.scalar(consulta))
