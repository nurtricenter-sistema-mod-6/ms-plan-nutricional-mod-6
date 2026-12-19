"""Pruebas del caso de uso `CrearPlanUseCase`.

Particularidad: este caso de uso no recupera nada del repositorio, solo construye
el agregado y lo guarda. Para inspeccionar lo que se guardó se usa
`plan_repo_mock.guardar.await_args.args[0]`, que devuelve el primer argumento
posicional con el que se llamó al mock.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from plan_nutricional.application.commands.commands import (
    CrearPlanCommand,
    NecesidadNutricionalData,
)
from plan_nutricional.application.use_cases.crear_plan import CrearPlanUseCase
from plan_nutricional.domain.exceptions import (
    AsesoramientoNoHabilitadoError,
    IdInvalidoError,
)
from plan_nutricional.domain.model import EstadoPlan


@pytest.fixture
def necesidad_data() -> NecesidadNutricionalData:
    return NecesidadNutricionalData(
        calorias=Decimal("2000"),
        proteinas=Decimal("120"),
        grasas=Decimal("60"),
        carbohidratos=Decimal("250"),
    )


async def test_crear_plan_guarda_un_plan_activo_con_los_datos_del_comando(
    plan_repo_mock, asesoramiento_repo_mock, necesidad_data
):
    # Arrange
    paciente_id = uuid4()
    caso_de_uso = CrearPlanUseCase(plan_repo_mock, asesoramiento_repo_mock)
    cmd = CrearPlanCommand(
        paciente_id=paciente_id,
        fecha_inicio=date(2026, 1, 1),
        duracion_dias=30,
        necesidad=necesidad_data,
        recomendacion_texto="Dieta hipocalórica",
    )

    # Act
    plan = await caso_de_uso.ejecutar(cmd)

    # Assert — el plan devuelto es exactamente el que se persistió
    plan_repo_mock.guardar.assert_awaited_once()
    plan_guardado = plan_repo_mock.guardar.await_args.args[0]
    assert plan_guardado is plan
    assert plan_guardado.paciente_id == paciente_id
    assert plan_guardado.estado is EstadoPlan.ACTIVO
    assert plan_guardado.duracion.dias == 30
    assert plan_guardado.fecha_fin == date(2026, 1, 30)


@pytest.mark.parametrize("duracion_invalida", [7, 0, 45])
async def test_crear_plan_con_duracion_no_permitida_no_persiste_nada(
    plan_repo_mock, asesoramiento_repo_mock, necesidad_data, duracion_invalida
):
    # Arrange
    caso_de_uso = CrearPlanUseCase(plan_repo_mock, asesoramiento_repo_mock)
    cmd = CrearPlanCommand(
        paciente_id=uuid4(),
        fecha_inicio=date(2026, 1, 1),
        duracion_dias=duracion_invalida,
        necesidad=necesidad_data,
        recomendacion_texto="Dieta hipocalórica",
    )

    # Act / Assert — falla al construir el Value Object DuracionPlan
    with pytest.raises(ValueError, match="15 o 30 días"):
        await caso_de_uso.ejecutar(cmd)

    plan_repo_mock.guardar.assert_not_awaited()


async def test_crear_plan_con_recomendacion_vacia_no_persiste_nada(
    plan_repo_mock, asesoramiento_repo_mock, necesidad_data
):
    # Arrange
    caso_de_uso = CrearPlanUseCase(plan_repo_mock, asesoramiento_repo_mock)
    cmd = CrearPlanCommand(
        paciente_id=uuid4(),
        fecha_inicio=date(2026, 1, 1),
        duracion_dias=15,
        necesidad=necesidad_data,
        recomendacion_texto="   ",
    )

    # Act / Assert
    with pytest.raises(ValueError, match="no puede estar vacía"):
        await caso_de_uso.ejecutar(cmd)

    plan_repo_mock.guardar.assert_not_awaited()


async def test_crear_plan_con_macronutriente_negativo_no_persiste_nada(
    plan_repo_mock, asesoramiento_repo_mock
):
    # Arrange
    caso_de_uso = CrearPlanUseCase(plan_repo_mock, asesoramiento_repo_mock)
    cmd = CrearPlanCommand(
        paciente_id=uuid4(),
        fecha_inicio=date(2026, 1, 1),
        duracion_dias=15,
        necesidad=NecesidadNutricionalData(
            calorias=Decimal("-100"),
            proteinas=Decimal("120"),
            grasas=Decimal("60"),
            carbohidratos=Decimal("250"),
        ),
        recomendacion_texto="Dieta hipocalórica",
    )

    # Act / Assert
    with pytest.raises(ValueError, match="calorias"):
        await caso_de_uso.ejecutar(cmd)

    plan_repo_mock.guardar.assert_not_awaited()


# ---------------------------------------------------------------------------
# I-P8: el plan es el producto de un asesoramiento contratado (R-4)
# ---------------------------------------------------------------------------


async def test_crear_plan_sin_asesoramiento_habilitado_lanza_error_y_no_persiste(
    plan_repo_mock, asesoramiento_repo_mock, necesidad_data
):
    # Arrange
    paciente_id = uuid4()
    asesoramiento_repo_mock.tiene_asesoramiento_habilitado.return_value = False
    caso_de_uso = CrearPlanUseCase(plan_repo_mock, asesoramiento_repo_mock)
    cmd = CrearPlanCommand(
        paciente_id=paciente_id,
        fecha_inicio=date(2026, 1, 1),
        duracion_dias=15,
        necesidad=necesidad_data,
        recomendacion_texto="Dieta hipocalórica",
    )

    # Act / Assert
    with pytest.raises(AsesoramientoNoHabilitadoError):
        await caso_de_uso.ejecutar(cmd)

    asesoramiento_repo_mock.tiene_asesoramiento_habilitado.assert_awaited_once_with(
        paciente_id
    )
    plan_repo_mock.guardar.assert_not_awaited()


async def test_crear_plan_con_paciente_en_ceros_responde_id_invalido_antes_de_consultar_el_asesoramiento(
    plan_repo_mock, asesoramiento_repo_mock, necesidad_data
):
    # Arrange
    asesoramiento_repo_mock.tiene_asesoramiento_habilitado.return_value = False
    caso_de_uso = CrearPlanUseCase(plan_repo_mock, asesoramiento_repo_mock)
    cmd = CrearPlanCommand(
        paciente_id=UUID(int=0),
        fecha_inicio=date(2026, 1, 1),
        duracion_dias=15,
        necesidad=necesidad_data,
        recomendacion_texto="Dieta hipocalórica",
    )

    # Act / Assert
    with pytest.raises(IdInvalidoError):
        await caso_de_uso.ejecutar(cmd)

    asesoramiento_repo_mock.tiene_asesoramiento_habilitado.assert_not_awaited()
    plan_repo_mock.guardar.assert_not_awaited()
