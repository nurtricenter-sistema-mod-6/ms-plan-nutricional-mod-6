"""H3 (R-13): `X-Correlation-Id` de punta a punta, contra la app y PostgreSQL reales.

- Toda respuesta trae la cabecera con el id efectivo: el recibido si es válido
  (`^[A-Za-z0-9._-]{1,64}$`) o uno nuevo; también los errores (401, 404, 415, 500).
- La fila de outbox que escribe una petición guarda ese id en `correlation_id`; el repositorio
  usado sin contexto (fuera de una petición) guarda uno nuevo.

El middleware como ASGI puro se prueba en `tests/unit/presentation/test_correlacion_middleware.py`.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from plan_nutricional.domain.model import (
    DuracionPlan,
    NecesidadNutricional,
    PlanNutricional,
    RecomendacionNutricional,
)
from plan_nutricional.infrastructure.correlacion import es_valido
from plan_nutricional.infrastructure.persistence.orm_models import OutboxORM
from plan_nutricional.infrastructure.persistence.plan_repository_impl import (
    PlanNutricionalRepositoryImpl,
)
from plan_nutricional.presentation.api.correlacion import CorrelacionDeSolicitud
from plan_nutricional.presentation.api.exception_handlers import (
    register_exception_handlers,
)
from tests.integration.test_planes_api_flujo_correcto import cuerpo_plan

pytestmark = pytest.mark.integration

CABECERA = "X-Correlation-Id"


async def test_un_id_valido_se_devuelve_en_la_respuesta(cliente):
    # Act
    respuesta = await cliente.get("/planes", headers={CABECERA: "pedido-42.a_b"})

    # Assert
    assert respuesta.status_code == 200
    assert respuesta.headers[CABECERA] == "pedido-42.a_b"


async def test_sin_cabecera_la_respuesta_trae_un_id_generado_valido(cliente):
    # Act
    respuesta = await cliente.get("/planes")

    # Assert
    assert es_valido(respuesta.headers[CABECERA])


@pytest.mark.parametrize(
    "invalido", ["con espacios", "x" * 65], ids=["espacios", "mas_de_64"]
)
async def test_un_id_invalido_se_reemplaza_y_la_peticion_no_se_rechaza(
    cliente, invalido
):
    # Act
    respuesta = await cliente.get("/planes", headers={CABECERA: invalido})

    # Assert
    assert respuesta.status_code == 200
    assert respuesta.headers[CABECERA] != invalido
    assert es_valido(respuesta.headers[CABECERA])


async def test_un_401_sin_token_tambien_trae_el_id(cliente):
    # Act
    respuesta = await cliente.get(
        "/planes", headers={"Authorization": "", CABECERA: "pedido-401"}
    )

    # Assert
    assert respuesta.status_code == 401
    assert respuesta.headers[CABECERA] == "pedido-401"


async def test_un_404_de_path_inexistente_tambien_trae_el_id(cliente):
    # Act
    respuesta = await cliente.get("/no-existe", headers={CABECERA: "pedido-404"})

    # Assert
    assert respuesta.status_code == 404
    assert respuesta.headers[CABECERA] == "pedido-404"


async def test_un_415_cortado_por_los_limites_tambien_trae_el_id(cliente):
    # Act — LimitesDeSolicitud responde antes de llegar al endpoint
    respuesta = await cliente.post(
        "/planes",
        content=b"x",
        headers={"Content-Type": "text/plain", CABECERA: "pedido-415"},
    )

    # Assert
    assert respuesta.status_code == 415
    assert respuesta.headers[CABECERA] == "pedido-415"


async def test_un_500_de_una_excepcion_no_controlada_tambien_trae_el_id():
    # Arrange — mismo pipeline y middleware que main.py, con una ruta que falla
    app_de_prueba = FastAPI()
    register_exception_handlers(app_de_prueba)
    app_de_prueba.add_middleware(CorrelacionDeSolicitud)

    @app_de_prueba.get("/falla")
    async def _falla():
        raise RuntimeError("bug")

    transporte = ASGITransport(app=app_de_prueba, raise_app_exceptions=False)

    # Act
    async with AsyncClient(
        transport=transporte, base_url="http://test"
    ) as cliente_de_prueba:
        respuesta = await cliente_de_prueba.get(
            "/falla", headers={CABECERA: "pedido-500"}
        )

    # Assert
    assert respuesta.status_code == 500
    assert respuesta.json()["codigo"] == "ERROR_INTERNO"
    assert respuesta.headers[CABECERA] == "pedido-500"


async def _fila_de_outbox_del_paciente(fabrica_sesion, paciente_id: str) -> OutboxORM:
    async with fabrica_sesion() as session:
        consulta = select(OutboxORM).where(
            OutboxORM.payload["paciente_id"].astext == paciente_id
        )
        return (await session.execute(consulta)).scalar_one()


async def test_la_fila_de_outbox_de_una_peticion_guarda_su_correlation_id(
    cliente, fabrica_sesion, paciente_asesorado
):
    # Arrange
    paciente_id = await paciente_asesorado()

    # Act
    respuesta = await cliente.post(
        "/planes", json=cuerpo_plan(paciente_id), headers={CABECERA: "pedido-outbox"}
    )

    # Assert
    assert respuesta.status_code == 200
    fila = await _fila_de_outbox_del_paciente(fabrica_sesion, paciente_id)
    assert fila.correlation_id == "pedido-outbox"


async def test_la_fila_de_outbox_escrita_sin_contexto_guarda_un_correlation_id_nuevo(
    fabrica_sesion,
):
    # Arrange — el repositorio usado fuera de una petición
    plan = PlanNutricional.crear(
        paciente_id=uuid4(),
        fecha_inicio=date(2026, 1, 1),
        duracion=DuracionPlan(dias=15),
        necesidad=NecesidadNutricional(
            calorias=Decimal("2000"),
            proteinas=Decimal("100"),
            grasas=Decimal("70"),
            carbohidratos=Decimal("250"),
        ),
        recomendacion=RecomendacionNutricional(texto="Dieta hipocalórica"),
    )

    # Act
    async with fabrica_sesion() as session, session.begin():
        await PlanNutricionalRepositoryImpl(session).guardar(plan)

    # Assert
    fila = await _fila_de_outbox_del_paciente(fabrica_sesion, str(plan.paciente_id))
    assert es_valido(fila.correlation_id)
