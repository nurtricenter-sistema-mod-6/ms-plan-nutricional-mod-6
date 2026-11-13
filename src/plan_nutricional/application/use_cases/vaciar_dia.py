from plan_nutricional.application.commands.commands import VaciarDiaCommand
from plan_nutricional.domain.exceptions import PlanNoEncontradoError
from plan_nutricional.domain.repositories import PlanNutricionalRepository


class VaciarDiaUseCase:
    """Quita los tiempos de comida de un día; el día sigue en el plan (I-P, S18)."""

    def __init__(self, repo: PlanNutricionalRepository) -> None:
        self._repo = repo

    async def ejecutar(self, cmd: VaciarDiaCommand) -> None:
        plan = await self._repo.obtener_por_id(cmd.plan_id)
        if plan is None:
            raise PlanNoEncontradoError(cmd.plan_id)

        plan.vaciar_dia(cmd.numero_dia)
        await self._repo.guardar(plan)
