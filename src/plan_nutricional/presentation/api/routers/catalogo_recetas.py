from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from plan_nutricional.application.commands import (
    ActualizarRecetaCatalogoCommand,
    CambiarEstadoRecetaCatalogoCommand,
    CrearRecetaCatalogoCommand,
)
from plan_nutricional.application.queries import (
    ListarRecetasCatalogoQuery,
    ObtenerRecetaCatalogoPorIdQuery,
)
from plan_nutricional.application.use_cases import (
    ActualizarRecetaCatalogoUseCase,
    CambiarEstadoRecetaCatalogoUseCase,
    CrearRecetaCatalogoUseCase,
    ListarRecetasCatalogoHandler,
    ObtenerRecetaCatalogoPorIdHandler,
)
from plan_nutricional.domain.exceptions import RecetaCatalogoNoEncontradaError
from plan_nutricional.domain.repositories import RecetaCatalogoRepository
from plan_nutricional.infrastructure.persistence import (
    RecetaCatalogoRepositoryImpl,
    get_db_session,
)
from plan_nutricional.presentation.api.schemas import (
    ActualizarRecetaCatalogoRequest,
    CrearRecetaCatalogoRequest,
    RecetaCatalogoResponse,
    receta_catalogo_to_response,
)

router = APIRouter(prefix="/catalogo-recetas", tags=["catalogo-recetas"])


async def _get_repo(
    # Sonar python:S930 es un falso positivo: Depends acepta scope desde FastAPI 0.121.
    session: AsyncSession = Depends(get_db_session, scope="function"),  # NOSONAR
) -> RecetaCatalogoRepository:
    return RecetaCatalogoRepositoryImpl(session)


@router.post("", response_model=RecetaCatalogoResponse)
async def crear_receta_catalogo(
    body: CrearRecetaCatalogoRequest,
    repo: RecetaCatalogoRepository = Depends(_get_repo),
):
    uc = CrearRecetaCatalogoUseCase(repo)
    receta = await uc.ejecutar(
        CrearRecetaCatalogoCommand(
            nombre=body.nombre,
            descripcion=body.descripcion,
            instrucciones=body.instrucciones,
            cantidad=body.cantidad,
            unidad=body.unidad,
        )
    )
    # Se relee para devolver las fechas de auditoría que fijó la persistencia (D8).
    return receta_catalogo_to_response(await repo.obtener_por_id(receta.id) or receta)


@router.get("", response_model=list[RecetaCatalogoResponse])
async def listar_recetas_catalogo(
    solo_activas: bool = False,
    repo: RecetaCatalogoRepository = Depends(_get_repo),
):
    handler = ListarRecetasCatalogoHandler(repo)
    recetas = await handler.ejecutar(
        ListarRecetasCatalogoQuery(solo_activas=solo_activas)
    )
    return [receta_catalogo_to_response(r) for r in recetas]


@router.get("/{receta_catalogo_id}", response_model=RecetaCatalogoResponse)
async def obtener_receta_catalogo(
    receta_catalogo_id: UUID,
    repo: RecetaCatalogoRepository = Depends(_get_repo),
):
    handler = ObtenerRecetaCatalogoPorIdHandler(repo)
    receta = await handler.ejecutar(
        ObtenerRecetaCatalogoPorIdQuery(receta_catalogo_id=receta_catalogo_id)
    )
    if receta is None:
        raise RecetaCatalogoNoEncontradaError(receta_catalogo_id)
    return receta_catalogo_to_response(receta)


@router.patch("/{receta_catalogo_id}", response_model=RecetaCatalogoResponse)
async def actualizar_receta_catalogo(
    receta_catalogo_id: UUID,
    body: ActualizarRecetaCatalogoRequest,
    repo: RecetaCatalogoRepository = Depends(_get_repo),
):
    uc = ActualizarRecetaCatalogoUseCase(repo)
    receta = await uc.ejecutar(
        ActualizarRecetaCatalogoCommand(
            receta_catalogo_id=receta_catalogo_id,
            nombre=body.nombre,
            descripcion=body.descripcion,
            instrucciones=body.instrucciones,
            cantidad=body.cantidad,
            unidad=body.unidad,
        )
    )
    return receta_catalogo_to_response(await repo.obtener_por_id(receta.id) or receta)


@router.patch("/{receta_catalogo_id}/activar", response_model=RecetaCatalogoResponse)
async def activar_receta_catalogo(
    receta_catalogo_id: UUID,
    repo: RecetaCatalogoRepository = Depends(_get_repo),
):
    uc = CambiarEstadoRecetaCatalogoUseCase(repo)
    await uc.ejecutar(
        CambiarEstadoRecetaCatalogoCommand(
            receta_catalogo_id=receta_catalogo_id, activa=True
        )
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return receta_catalogo_to_response(await repo.obtener_por_id(receta_catalogo_id))


@router.patch("/{receta_catalogo_id}/desactivar", response_model=RecetaCatalogoResponse)
async def desactivar_receta_catalogo(
    receta_catalogo_id: UUID,
    repo: RecetaCatalogoRepository = Depends(_get_repo),
):
    uc = CambiarEstadoRecetaCatalogoUseCase(repo)
    await uc.ejecutar(
        CambiarEstadoRecetaCatalogoCommand(
            receta_catalogo_id=receta_catalogo_id, activa=False
        )
    )
    # A5: 200 con el recurso como lo devuelve su GET.
    return receta_catalogo_to_response(await repo.obtener_por_id(receta_catalogo_id))
