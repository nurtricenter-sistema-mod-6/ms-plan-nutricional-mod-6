"""Fixtures compartidas por toda la suite de pruebas.

Se divide en dos bloques:

1. **Builders de dominio** — construyen objetos reales del modelo para no repetir
   el mismo armado en cada test.
2. **Mocks de los puertos** — dobles de prueba que sustituyen a los repositorios.
"""

import os

# S6 (R-8): la configuración no trae secreto del JWT. Los tests usan uno propio, fijado antes de
# importar `settings` (se instancia al importarse).
os.environ.setdefault("JWT_SECRET", "secreto-de-pruebas-de-al-menos-32-bytes-de-largo")


from datetime import date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from plan_nutricional.application.reloj import ZONA_NEGOCIO, Reloj
from plan_nutricional.domain.model import (
    DuracionPlan,
    EstadoPlan,
    NecesidadNutricional,
    PlanNutricional,
    PlantillaPlan,
    RecetaCatalogo,
    RecomendacionNutricional,
)
from plan_nutricional.domain.repositories import (
    AsesoramientoRepository,
    PlanNutricionalRepository,
    PlantillaPlanRepository,
    RecetaCatalogoRepository,
)

# Fecha fija: los tests nunca deben depender de "hoy", o dejarían de ser
# deterministas y fallarían en función del día en que se ejecuten.
FECHA_INICIO = date(2026, 1, 1)


# ---------------------------------------------------------------------------
# Builders de dominio
# ---------------------------------------------------------------------------

@pytest.fixture
def necesidad() -> NecesidadNutricional:
    """Necesidad nutricional válida de referencia."""
    return NecesidadNutricional(
        calorias=Decimal("2000"),
        proteinas=Decimal("120"),
        grasas=Decimal("60"),
        carbohidratos=Decimal("250"),
    )


@pytest.fixture
def construir_plan(necesidad):
    """Factory de PlanNutricional.

    Por defecto devuelve un plan de 15 días, en estado ACTIVO. El plan nace con
    sus días 1..N vacíos (invariante I-P). Los parámetros permiten variar solo lo
    que el test necesita:

        plan = construir_plan()                              # 15 días vacíos
        plan = construir_plan(dias_duracion=30)              # 30 días vacíos
        plan = construir_plan(estado=EstadoPlan.FINALIZADO)  # no modificable
    """

    def _construir(
        dias_duracion: int = 15,
        estado: EstadoPlan = EstadoPlan.ACTIVO,
    ) -> PlanNutricional:
        plan = PlanNutricional.crear(
            paciente_id=uuid4(),
            fecha_inicio=FECHA_INICIO,
            duracion=DuracionPlan(dias=dias_duracion),
            necesidad=necesidad,
            recomendacion=RecomendacionNutricional(texto="Dieta hipocalórica"),
        )
        # El estado se cambia al final: un plan no ACTIVO no admite cambios.
        if estado is not EstadoPlan.ACTIVO:
            plan.cambiar_estado(estado, FECHA_INICIO)
        return plan

    return _construir


@pytest.fixture
def receta_catalogo() -> RecetaCatalogo:
    """Receta del catálogo, activa, con porción por defecto de 250 g."""
    return RecetaCatalogo.crear(
        nombre="Avena con frutas",
        descripcion="Desayuno alto en fibra",
        instrucciones="Mezclar la avena con la fruta picada y servir.",
        cantidad=Decimal("250"),
        unidad="g",
    )


@pytest.fixture
def construir_plantilla():
    """Factory de PlantillaPlan vacía, de 15 días por defecto."""

    def _construir(dias_duracion: int = 15) -> PlantillaPlan:
        return PlantillaPlan.crear(
            nombre="Plantilla hipocalórica",
            descripcion="Base de 15 días para pacientes con sobrepeso",
            duracion=DuracionPlan(dias=dias_duracion),
        )

    return _construir


# ---------------------------------------------------------------------------
# Reloj del negocio (D7)
# ---------------------------------------------------------------------------

class RelojFijo(Reloj):
    """Reloj de prueba: siempre devuelve el mismo instante, en hora de La Paz."""

    def __init__(self, instante: datetime) -> None:
        self._instante = instante

    def ahora(self) -> datetime:
        return self._instante


@pytest.fixture
def reloj_fijo() -> RelojFijo:
    """10 de marzo de 2026 a las 09:00 en La Paz."""
    return RelojFijo(datetime(2026, 3, 10, 9, 0, tzinfo=ZONA_NEGOCIO))


# ---------------------------------------------------------------------------
# Mocks de los puertos (interfaces ABC definidas en el dominio)
# ---------------------------------------------------------------------------

@pytest.fixture
def plan_repo_mock() -> AsyncMock:
    """Doble de PlanNutricionalRepository (guardar / obtener_por_id / ...)."""
    return AsyncMock(spec=PlanNutricionalRepository)


@pytest.fixture
def catalogo_repo_mock() -> AsyncMock:
    """Doble de RecetaCatalogoRepository. Por defecto ningún nombre está ocupado."""
    mock = AsyncMock(spec=RecetaCatalogoRepository)
    mock.existe_con_nombre.return_value = False
    return mock


@pytest.fixture
def asesoramiento_repo_mock() -> AsyncMock:
    """Doble de AsesoramientoRepository. Por defecto el paciente tiene el asesoramiento habilitado (I-P8)."""
    mock = AsyncMock(spec=AsesoramientoRepository)
    mock.tiene_asesoramiento_habilitado.return_value = True
    return mock


@pytest.fixture
def plantilla_repo_mock() -> AsyncMock:
    """Doble de PlantillaPlanRepository. Por defecto ningún nombre está ocupado."""
    mock = AsyncMock(spec=PlantillaPlanRepository)
    mock.existe_con_nombre.return_value = False
    return mock
