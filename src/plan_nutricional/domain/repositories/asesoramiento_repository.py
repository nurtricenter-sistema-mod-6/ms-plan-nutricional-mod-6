from abc import ABC, abstractmethod
from uuid import UUID


class AsesoramientoRepository(ABC):
    """Réplica de los asesoramientos contratados en ms-contratos (`asesoramientos_habilitados`).

    La alimentan `servicio.contratado` (ASESORAMIENTO) y `contrato.cancelado`; crear un plan la
    consulta (I-P8).
    """

    @abstractmethod
    async def tiene_asesoramiento_habilitado(self, paciente_id: UUID) -> bool:
        """El paciente tiene al menos un ASESORAMIENTO contratado y no cancelado."""
