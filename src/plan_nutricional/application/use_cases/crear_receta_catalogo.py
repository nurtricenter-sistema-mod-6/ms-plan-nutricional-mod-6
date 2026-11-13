from plan_nutricional.application.commands.commands import CrearRecetaCatalogoCommand
from plan_nutricional.domain.exceptions import RecetaCatalogoDuplicadaError
from plan_nutricional.domain.model import RecetaCatalogo
from plan_nutricional.domain.repositories import RecetaCatalogoRepository


class CrearRecetaCatalogoUseCase:
    def __init__(self, repo: RecetaCatalogoRepository) -> None:
        self._repo = repo

    async def ejecutar(self, cmd: CrearRecetaCatalogoCommand) -> RecetaCatalogo:
        # La unicidad del nombre abarca todo el catálogo: la comprueba el repositorio.
        if await self._repo.existe_con_nombre(cmd.nombre):
            raise RecetaCatalogoDuplicadaError(cmd.nombre)
        receta = RecetaCatalogo.crear(
            nombre=cmd.nombre,
            descripcion=cmd.descripcion,
            instrucciones=cmd.instrucciones,
            cantidad=cmd.cantidad,
            unidad=cmd.unidad,
        )
        await self._repo.guardar(receta)
        return receta
