from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from plan_nutricional.application.commands import (
    AgregarRecetaCommand,
    AgregarRecetaDesdeCatalogoCommand,
    AgregarTiempoComidaCommand,
    CambiarEstadoPlanCommand,
    CrearPlanCommand,
    CrearPlanDesdePlantillaCommand,
    EliminarRecetaCommand,
    EliminarTiempoComidaCommand,
    ModificarRecomendacionCommand,
    NecesidadNutricionalData,
    VaciarDiaCommand,
)
from plan_nutricional.application.queries import (
    ListarPlanesActivosQuery,
    ObtenerPlanesPacienteQuery,
    ObtenerPlanPorIdQuery,
)
from plan_nutricional.application.use_cases import (
    AgregarRecetaUseCase,
    AgregarRecetaDesdeCatalogoUseCase,
    AgregarTiempoComidaUseCase,
    CambiarEstadoPlanUseCase,
    CrearPlanDesdePlantillaUseCase,
    CrearPlanUseCase,
    EliminarRecetaUseCase,
    EliminarTiempoComidaUseCase,
    ListarPlanesActivosHandler,
    ModificarRecomendacionUseCase,
    ObtenerPlanesPacienteHandler,
    ObtenerPlanPorIdHandler,
    VaciarDiaUseCase,
)
from plan_nutricional.application.reloj import Reloj
from plan_nutricional.domain.exceptions import PlanNoEncontradoError
from plan_nutricional.domain.model import TipoTiempoComida
from plan_nutricional.domain.repositories import (
    AsesoramientoRepository,
    PlanNutricionalRepository,
    PlantillaPlanRepository,
    RecetaCatalogoRepository,
)
from plan_nutricional.infrastructure.persistence import (
    AsesoramientoRepositoryImpl,
    PlanNutricionalRepositoryImpl,
    PlantillaPlanRepositoryImpl,
    RecetaCatalogoRepositoryImpl,
    get_db_session,
)
from plan_nutricional.infrastructure.reloj import RelojSistema
from plan_nutricional.presentation.api.schemas import (
    AgregarRecetaDesdeCatalogoRequest,
    AgregarRecetaRequest,
    AgregarTiempoComidaRequest,
    CambiarEstadoPlanRequest,
    CrearPlanDesdePlantillaRequest,
    CrearPlanRequest,
    ModificarRecomendacionRequest,
    PlanResponse,
    plan_to_response,
)
from plan_nutricional.presentation.api.security import (
    paciente_del_token,
    proteger,
    usuario_actual,
    verificar_pertenencia,
)

router = APIRouter(prefix="/planes", tags=["planes"])

# D7: el listado global no lo ve el paciente (solo sus propios planes, por pertenencia).
_solo_personal = [
    Depends(
        proteger(
            lectura=("admin", "nutricionista"), escritura=("admin", "nutricionista")
        )
    )
]


async def _get_repo(
    # Sonar python:S930 es un falso positivo: Depends acepta scope desde FastAPI 0.121.
    session: AsyncSession = Depends(get_db_session, scope="function"),  # NOSONAR
) -> PlanNutricionalRepository:
    return PlanNutricionalRepositoryImpl(session)


async def _get_catalogo_repo(
    session: AsyncSession = Depends(get_db_session, scope="function"),
) -> RecetaCatalogoRepository:
    return RecetaCatalogoRepositoryImpl(session)


async def _get_plantilla_repo(
    session: AsyncSession = Depends(get_db_session, scope="function"),
) -> PlantillaPlanRepository:
    return PlantillaPlanRepositoryImpl(session)


async def _get_asesoramiento_repo(
    session: AsyncSession = Depends(get_db_session, scope="function"),
) -> AsesoramientoRepository:
    return AsesoramientoRepositoryImpl(session)


def _get_reloj() -> Reloj:
    """D7: el "hoy" del negocio es el de America/La_Paz. Los tests lo sustituyen."""
    return RelojSistema()


# ── Planes ─────────────────────────────────────────────────────────────────────


@router.post("", response_model=PlanResponse)
async def crear_plan(
    body: CrearPlanRequest,
    repo: PlanNutricionalRepository = Depends(_get_repo),
    asesoramientos: AsesoramientoRepository = Depends(_get_asesoramiento_repo),
):
    uc = CrearPlanUseCase(repo, asesoramientos)
    cmd = CrearPlanCommand(
        paciente_id=body.paciente_id,
        fecha_inicio=body.fecha_inicio,
        duracion_dias=body.duracion_dias,
        necesidad=NecesidadNutricionalData(
            calorias=body.necesidad.calorias,
            proteinas=body.necesidad.proteinas,
            grasas=body.necesidad.grasas,
            carbohidratos=body.necesidad.carbohidratos,
        ),
        recomendacion_texto=body.recomendacion_texto,
    )
    plan = await uc.ejecutar(cmd)
    # Se relee para devolver las fechas de auditoría que fijó la persistencia (D8).
    return plan_to_response(await repo.obtener_por_id(plan.id) or plan)


@router.post("/desde-plantilla", response_model=PlanResponse)
async def crear_plan_desde_plantilla(
    body: CrearPlanDesdePlantillaRequest,
    repo: PlanNutricionalRepository = Depends(_get_repo),
    plantilla_repo: PlantillaPlanRepository = Depends(_get_plantilla_repo),
    catalogo_repo: RecetaCatalogoRepository = Depends(_get_catalogo_repo),
    asesoramientos: AsesoramientoRepository = Depends(_get_asesoramiento_repo),
):
    uc = CrearPlanDesdePlantillaUseCase(
        repo, plantilla_repo, catalogo_repo, asesoramientos
    )
    cmd = CrearPlanDesdePlantillaCommand(
        plantilla_id=body.plantilla_id,
        paciente_id=body.paciente_id,
        fecha_inicio=body.fecha_inicio,
        necesidad=NecesidadNutricionalData(
            calorias=body.necesidad.calorias,
            proteinas=body.necesidad.proteinas,
            grasas=body.necesidad.grasas,
            carbohidratos=body.necesidad.carbohidratos,
        ),
        recomendacion_texto=body.recomendacion_texto,
    )
    plan = await uc.ejecutar(cmd)
    return plan_to_response(await repo.obtener_por_id(plan.id) or plan)


@router.get("", response_model=list[PlanResponse], dependencies=_solo_personal)
async def listar_planes_activos(repo: PlanNutricionalRepository = Depends(_get_repo)):
    handler = ListarPlanesActivosHandler(repo)
    planes = await handler.ejecutar(ListarPlanesActivosQuery())
    return [plan_to_response(p) for p in planes]


@router.get("/paciente/{paciente_id}", response_model=list[PlanResponse])
async def obtener_planes_paciente(
    paciente_id: UUID,
    request: Request,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    # S4: con rol paciente, solo los suyos (claim `paciente_id`).
    verificar_pertenencia(usuario_actual(request), paciente_id)
    handler = ObtenerPlanesPacienteHandler(repo)
    planes = await handler.ejecutar(ObtenerPlanesPacienteQuery(paciente_id=paciente_id))
    return [plan_to_response(p) for p in planes]


@router.get("/{plan_id}", response_model=PlanResponse)
async def obtener_plan(
    plan_id: UUID,
    request: Request,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    usuario = usuario_actual(request)
    # Un paciente sin `paciente_id` válido no puede probar pertenencia: 403 antes que 404.
    paciente_del_token(usuario)
    handler = ObtenerPlanPorIdHandler(repo)
    plan = await handler.ejecutar(ObtenerPlanPorIdQuery(plan_id=plan_id))
    if plan is None:
        raise PlanNoEncontradoError(plan_id)
    verificar_pertenencia(usuario, plan.paciente_id)
    return plan_to_response(plan)


@router.patch("/{plan_id}/recomendacion", response_model=PlanResponse)
async def modificar_recomendacion(
    plan_id: UUID,
    body: ModificarRecomendacionRequest,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    uc = ModificarRecomendacionUseCase(repo)
    await uc.ejecutar(ModificarRecomendacionCommand(plan_id=plan_id, texto=body.texto))
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))


@router.patch("/{plan_id}/estado", response_model=PlanResponse)
async def cambiar_estado_plan(
    plan_id: UUID,
    body: CambiarEstadoPlanRequest,
    repo: PlanNutricionalRepository = Depends(_get_repo),
    reloj: Reloj = Depends(_get_reloj),
):
    uc = CambiarEstadoPlanUseCase(repo, reloj)
    await uc.ejecutar(
        CambiarEstadoPlanCommand(plan_id=plan_id, nuevo_estado=body.nuevo_estado)
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))


# ── Días ───────────────────────────────────────────────────────────────────────
# I-P: el plan nace con sus días 1..N; no se agregan. DELETE vacía el día.


@router.delete("/{plan_id}/dias/{numero_dia}", response_model=PlanResponse)
async def vaciar_dia(
    plan_id: UUID,
    numero_dia: int,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    uc = VaciarDiaUseCase(repo)
    await uc.ejecutar(VaciarDiaCommand(plan_id=plan_id, numero_dia=numero_dia))
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))


# ── Tiempos de comida ──────────────────────────────────────────────────────────


@router.post("/{plan_id}/dias/{numero_dia}/tiempos", response_model=PlanResponse)
async def agregar_tiempo_comida(
    plan_id: UUID,
    numero_dia: int,
    body: AgregarTiempoComidaRequest,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    uc = AgregarTiempoComidaUseCase(repo)
    await uc.ejecutar(
        AgregarTiempoComidaCommand(
            plan_id=plan_id, numero_dia=numero_dia, tipo=body.tipo
        )
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))


@router.delete(
    "/{plan_id}/dias/{numero_dia}/tiempos/{tipo}", response_model=PlanResponse
)
async def eliminar_tiempo_comida(
    plan_id: UUID,
    numero_dia: int,
    tipo: TipoTiempoComida,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    uc = EliminarTiempoComidaUseCase(repo)
    await uc.ejecutar(
        EliminarTiempoComidaCommand(plan_id=plan_id, numero_dia=numero_dia, tipo=tipo)
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))


# ── Recetas ────────────────────────────────────────────────────────────────────


@router.post(
    "/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas", response_model=PlanResponse
)
async def agregar_receta(
    plan_id: UUID,
    numero_dia: int,
    tipo: TipoTiempoComida,
    body: AgregarRecetaRequest,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    uc = AgregarRecetaUseCase(repo)
    await uc.ejecutar(
        AgregarRecetaCommand(
            plan_id=plan_id,
            numero_dia=numero_dia,
            tipo=tipo,
            nombre=body.nombre,
            descripcion=body.descripcion,
            instrucciones=body.instrucciones,
            cantidad=body.cantidad,
            unidad=body.unidad,
        )
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))


@router.delete(
    "/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas/{receta_id}",
    response_model=PlanResponse,
)
async def eliminar_receta(
    plan_id: UUID,
    numero_dia: int,
    tipo: TipoTiempoComida,
    receta_id: UUID,
    repo: PlanNutricionalRepository = Depends(_get_repo),
):
    uc = EliminarRecetaUseCase(repo)
    await uc.ejecutar(
        EliminarRecetaCommand(
            plan_id=plan_id, numero_dia=numero_dia, tipo=tipo, receta_id=receta_id
        )
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))


@router.post(
    "/{plan_id}/dias/{numero_dia}/tiempos/{tipo}/recetas/desde-catalogo",
    response_model=PlanResponse,
)
async def agregar_receta_desde_catalogo(
    plan_id: UUID,
    numero_dia: int,
    tipo: TipoTiempoComida,
    body: AgregarRecetaDesdeCatalogoRequest,
    repo: PlanNutricionalRepository = Depends(_get_repo),
    catalogo_repo: RecetaCatalogoRepository = Depends(_get_catalogo_repo),
):
    uc = AgregarRecetaDesdeCatalogoUseCase(repo, catalogo_repo)
    await uc.ejecutar(
        AgregarRecetaDesdeCatalogoCommand(
            plan_id=plan_id,
            numero_dia=numero_dia,
            tipo=tipo,
            receta_catalogo_id=body.receta_catalogo_id,
            cantidad=body.cantidad,
            unidad=body.unidad,
        )
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return plan_to_response(await repo.obtener_por_id(plan_id))
