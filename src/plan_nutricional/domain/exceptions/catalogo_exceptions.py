from __future__ import annotations

from uuid import UUID

from plan_nutricional.domain.exceptions.plan_exceptions import (
    PlanNutricionalDomainError,
)


class RecetaCatalogoNoEncontradaError(PlanNutricionalDomainError):
    codigo = "RECETA_CATALOGO_NO_ENCONTRADA"

    def __init__(self, id: UUID):
        super().__init__(f"No se encontró una receta de catálogo con id '{id}'.")


class RecetaCatalogoInactivaError(PlanNutricionalDomainError):
    codigo = "RECETA_CATALOGO_INACTIVA"

    def __init__(self, id: UUID):
        super().__init__(
            f"La receta de catálogo con id '{id}' está inactiva y no puede utilizarse."
        )


class RecetaCatalogoDuplicadaError(PlanNutricionalDomainError):
    codigo = "RECETA_CATALOGO_DUPLICADA"

    def __init__(self, nombre: str):
        super().__init__(f"Ya existe una receta de catálogo con el nombre '{nombre}'.")
