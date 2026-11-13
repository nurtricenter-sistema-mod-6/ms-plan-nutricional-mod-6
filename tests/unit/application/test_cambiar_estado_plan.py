"""Pruebas del caso de uso `CambiarEstadoPlanUseCase`.

Los mocks son especialmente útiles aquí: permiten comprobar que ante una
transición inválida **no se persiste nada**, es decir, que no queda un estado
parcialmente aplicado en la base de datos.
"""

from uuid import uuid4

import pytest

from plan_nutricional.application.commands.commands import CambiarEstadoPlanCommand
from plan_nutricional.application.use_cases.cambiar_estado_plan import (
    CambiarEstadoPlanUseCase,
)
from plan_nutricional.domain.exceptions import (
    PlanNoEncontradoError,
    TransicionEstadoInvalidaError,
)
from plan_nutricional.domain.model import EstadoPlan


@pytest.mark.parametrize(
    "estado_destino", [EstadoPlan.FINALIZADO, EstadoPlan.CANCELADO]
)
async def test_cambiar_estado_desde_activo_persiste_el_plan(
    plan_repo_mock, construir_plan, reloj_fijo, estado_destino
):
    # Arrange
    plan = construir_plan()
    plan_repo_mock.obtener_por_id.return_value = plan
    caso_de_uso = CambiarEstadoPlanUseCase(plan_repo_mock, reloj_fijo)

    # Act
    await caso_de_uso.ejecutar(
        CambiarEstadoPlanCommand(plan_id=plan.id, nuevo_estado=estado_destino)
    )

    # Assert
    assert plan.estado is estado_destino
    plan_repo_mock.obtener_por_id.assert_awaited_once_with(plan.id)
    plan_repo_mock.guardar.assert_awaited_once_with(plan)


async def test_cambiar_estado_de_plan_inexistente_lanza_error_y_no_persiste(
    plan_repo_mock, reloj_fijo
):
    # Arrange
    plan_repo_mock.obtener_por_id.return_value = None
    caso_de_uso = CambiarEstadoPlanUseCase(plan_repo_mock, reloj_fijo)

    # Act / Assert
    with pytest.raises(PlanNoEncontradoError):
        await caso_de_uso.ejecutar(
            CambiarEstadoPlanCommand(
                plan_id=uuid4(), nuevo_estado=EstadoPlan.FINALIZADO
            )
        )

    plan_repo_mock.guardar.assert_not_awaited()


async def test_reactivar_un_plan_finalizado_lanza_error_y_no_persiste(
    plan_repo_mock, construir_plan, reloj_fijo
):
    # Arrange
    plan = construir_plan(estado=EstadoPlan.FINALIZADO)
    plan_repo_mock.obtener_por_id.return_value = plan
    caso_de_uso = CambiarEstadoPlanUseCase(plan_repo_mock, reloj_fijo)

    # Act / Assert — FINALIZADO es un estado terminal
    with pytest.raises(TransicionEstadoInvalidaError):
        await caso_de_uso.ejecutar(
            CambiarEstadoPlanCommand(plan_id=plan.id, nuevo_estado=EstadoPlan.ACTIVO)
        )

    assert plan.estado is EstadoPlan.FINALIZADO
    plan_repo_mock.guardar.assert_not_awaited()


async def test_finalizar_dos_veces_el_mismo_plan_lanza_error(
    plan_repo_mock, construir_plan, reloj_fijo
):
    # Arrange
    plan = construir_plan(estado=EstadoPlan.FINALIZADO)
    plan_repo_mock.obtener_por_id.return_value = plan
    caso_de_uso = CambiarEstadoPlanUseCase(plan_repo_mock, reloj_fijo)

    # Act / Assert
    with pytest.raises(TransicionEstadoInvalidaError):
        await caso_de_uso.ejecutar(
            CambiarEstadoPlanCommand(
                plan_id=plan.id, nuevo_estado=EstadoPlan.FINALIZADO
            )
        )

    plan_repo_mock.guardar.assert_not_awaited()


async def test_cancelar_publica_la_fecha_de_hoy_en_la_paz_y_no_la_de_utc(
    plan_repo_mock, construir_plan
):
    """S21: a las 22:30 del 10 de marzo en La Paz ya es 11 de marzo en UTC."""
    # Arrange
    from datetime import date, datetime, timezone

    from tests.conftest import RelojFijo

    plan = construir_plan()
    plan.extraer_eventos()
    plan_repo_mock.obtener_por_id.return_value = plan
    reloj = RelojFijo(datetime(2026, 3, 11, 2, 30, tzinfo=timezone.utc))
    caso_de_uso = CambiarEstadoPlanUseCase(plan_repo_mock, reloj)

    # Act
    await caso_de_uso.ejecutar(
        CambiarEstadoPlanCommand(plan_id=plan.id, nuevo_estado=EstadoPlan.CANCELADO)
    )

    # Assert
    assert plan.eventos[0].cancelado_el == date(2026, 3, 10)
    plan_repo_mock.guardar.assert_awaited_once_with(plan)
