"""Pruebas del caso de uso `VaciarDiaUseCase`.

Con la invariante I-P (S18, decisión D4) el plan tiene siempre sus días 1..N:
`DELETE /planes/{id}/dias/{n}` ya no borra el día, lo vacía (quita sus tiempos de
comida). El repositorio se sustituye por `AsyncMock(spec=PlanNutricionalRepository)`.
"""

from uuid import uuid4

import pytest

from plan_nutricional.application.commands.commands import VaciarDiaCommand
from plan_nutricional.application.use_cases.vaciar_dia import VaciarDiaUseCase
from plan_nutricional.domain.exceptions import (
    DiaFueraDeDuracionError,
    PlanNoEncontradoError,
    PlanNoModificableError,
)
from plan_nutricional.domain.model import EstadoPlan, TipoTiempoComida


async def test_vaciar_un_dia_quita_sus_tiempos_de_comida_y_persiste(
    plan_repo_mock, construir_plan
):
    # Arrange
    plan = construir_plan()
    plan.agregar_tiempo_comida(1, TipoTiempoComida.DESAYUNO)
    plan_repo_mock.obtener_por_id.return_value = plan
    caso_de_uso = VaciarDiaUseCase(plan_repo_mock)

    # Act
    await caso_de_uso.ejecutar(VaciarDiaCommand(plan_id=plan.id, numero_dia=1))

    # Assert
    assert len(plan.dias) == 15
    assert plan.dias[0].tiempos_comida == []
    plan_repo_mock.obtener_por_id.assert_awaited_once_with(plan.id)
    plan_repo_mock.guardar.assert_awaited_once_with(plan)


async def test_vaciar_un_dia_de_un_plan_inexistente_lanza_error_y_no_persiste(
    plan_repo_mock,
):
    # Arrange — devolver None es la forma de simular "el plan no existe"
    plan_repo_mock.obtener_por_id.return_value = None
    caso_de_uso = VaciarDiaUseCase(plan_repo_mock)

    # Act / Assert
    with pytest.raises(PlanNoEncontradoError):
        await caso_de_uso.ejecutar(VaciarDiaCommand(plan_id=uuid4(), numero_dia=1))

    plan_repo_mock.guardar.assert_not_awaited()


async def test_vaciar_un_dia_fuera_de_la_duracion_propaga_el_error_del_dominio(
    plan_repo_mock, construir_plan
):
    # Arrange
    plan = construir_plan()
    plan_repo_mock.obtener_por_id.return_value = plan
    caso_de_uso = VaciarDiaUseCase(plan_repo_mock)

    # Act / Assert — la regla la impone el agregado, no el caso de uso
    with pytest.raises(DiaFueraDeDuracionError):
        await caso_de_uso.ejecutar(VaciarDiaCommand(plan_id=plan.id, numero_dia=16))

    plan_repo_mock.guardar.assert_not_awaited()


async def test_vaciar_un_dia_de_un_plan_finalizado_no_persiste(
    plan_repo_mock, construir_plan
):
    # Arrange
    plan = construir_plan(estado=EstadoPlan.FINALIZADO)
    plan_repo_mock.obtener_por_id.return_value = plan
    caso_de_uso = VaciarDiaUseCase(plan_repo_mock)

    # Act / Assert
    with pytest.raises(PlanNoModificableError):
        await caso_de_uso.ejecutar(VaciarDiaCommand(plan_id=plan.id, numero_dia=1))

    plan_repo_mock.guardar.assert_not_awaited()
