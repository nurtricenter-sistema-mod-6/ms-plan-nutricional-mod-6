from plan_nutricional.application.commands.commands import CambiarEstadoPlanCommand
from plan_nutricional.application.reloj import Reloj
from plan_nutricional.domain.exceptions import PlanNoEncontradoError
from plan_nutricional.domain.repositories import PlanNutricionalRepository


class CambiarEstadoPlanUseCase:
    def __init__(self, repo: PlanNutricionalRepository, reloj: Reloj) -> None:
        self._repo = repo
        self._reloj = reloj

    async def ejecutar(self, cmd: CambiarEstadoPlanCommand) -> None:
        plan = await self._repo.obtener_por_id(cmd.plan_id)
        if plan is None:
            raise PlanNoEncontradoError(cmd.plan_id)

        # S21: la fecha de negocio (p. ej. `cancelado_el`) es la de hoy en La Paz.
        plan.cambiar_estado(cmd.nuevo_estado, self._reloj.hoy_negocio())
        await self._repo.guardar(plan)
