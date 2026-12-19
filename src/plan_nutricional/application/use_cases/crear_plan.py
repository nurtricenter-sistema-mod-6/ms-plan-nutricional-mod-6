from plan_nutricional.application.commands.commands import CrearPlanCommand
from plan_nutricional.domain.model import (
    DuracionPlan,
    NecesidadNutricional,
    PlanNutricional,
    RecomendacionNutricional,
)
from plan_nutricional.domain.exceptions import AsesoramientoNoHabilitadoError
from plan_nutricional.domain.repositories import (
    AsesoramientoRepository,
    PlanNutricionalRepository,
)


class CrearPlanUseCase:
    def __init__(
        self, repo: PlanNutricionalRepository, asesoramientos: AsesoramientoRepository
    ) -> None:
        self._repo = repo
        self._asesoramientos = asesoramientos

    async def ejecutar(self, cmd: CrearPlanCommand) -> PlanNutricional:
        plan = PlanNutricional.crear(
            paciente_id=cmd.paciente_id,
            fecha_inicio=cmd.fecha_inicio,
            duracion=DuracionPlan(dias=cmd.duracion_dias),
            necesidad=NecesidadNutricional(
                calorias=cmd.necesidad.calorias,
                proteinas=cmd.necesidad.proteinas,
                grasas=cmd.necesidad.grasas,
                carbohidratos=cmd.necesidad.carbohidratos,
            ),
            recomendacion=RecomendacionNutricional(texto=cmd.recomendacion_texto),
        )
        # I-P8 (R-4): después de crear(), para que I-P1/I-P2 conserven su código.
        if not await self._asesoramientos.tiene_asesoramiento_habilitado(
            plan.paciente_id
        ):
            raise AsesoramientoNoHabilitadoError(plan.paciente_id)
        await self._repo.guardar(plan)
        return plan
