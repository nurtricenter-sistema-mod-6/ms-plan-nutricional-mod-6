"""Pruebas de integración del agregado PlanNutricional — flujos incorrectos.

Las pruebas unitarias ya comprueban que el dominio lanza la excepción correcta.
Lo que aquí se verifica es lo que ninguna de ellas puede ver:

1. Que `presentation/api/exception_handlers.py` traduce cada excepción de dominio
   al **status HTTP y al `codigo`** del cuerpo común `{codigo, mensaje}` (D2):
   regla de negocio, entrada inválida o recurso inexistente 400 (nunca 422; D2: el
   404 queda solo para un path que no existe) y conflicto 409.
2. Que tras un error **no queda nada escrito** en la base — es decir, que el
   `rollback` de `get_db_session` funciona de verdad. Es el equivalente
   integrado del `plan_repo_mock.guardar.assert_not_awaited()` de las unitarias.
"""

from uuid import uuid4

import pytest

from plan_nutricional.infrastructure.messaging.manejadores import (
    contrato_cancelado,
    servicio_contratado,
)
from tests.integration.test_planes_api_flujo_correcto import cuerpo_plan

pytestmark = pytest.mark.integration


async def _crear_plan(cliente, paciente_asesorado, duracion_dias: int = 15) -> str:
    """Crea un plan válido y devuelve su id."""
    respuesta = await cliente.post(
        "/planes", json=cuerpo_plan(await paciente_asesorado(), duracion_dias)
    )
    assert respuesta.status_code == 200
    return respuesta.json()["id"]


# ---------------------------------------------------------------------------
# 400 — recursos que no existen (D2)
# ---------------------------------------------------------------------------


async def test_obtener_plan_inexistente_devuelve_400_con_codigo(cliente):
    # Arrange
    plan_id = uuid4()

    # Act
    respuesta = await cliente.get(f"/planes/{plan_id}")

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "PLAN_NO_ENCONTRADO"
    assert str(plan_id) in respuesta.json()["mensaje"]


async def test_agregar_tiempo_comida_a_plan_inexistente_devuelve_400(cliente):
    # Arrange
    plan_id = uuid4()

    # Act
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "CENA"}
    )

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "PLAN_NO_ENCONTRADO"


async def test_agregar_dia_ya_no_existe_como_endpoint_y_devuelve_404(
    cliente, paciente_asesorado
):
    """D4: el plan nace con sus días; `POST /planes/{id}/dias` se eliminó (no hay ruta)."""
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.post(f"/planes/{plan_id}/dias", json={"numeroDia": 1})

    # Assert
    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "RECURSO_NO_ENCONTRADO"


# ---------------------------------------------------------------------------
# 409 — conflictos con el estado actual del agregado
# ---------------------------------------------------------------------------


async def test_agregar_tiempo_comida_duplicado_devuelve_409_y_no_lo_persiste(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)
    await cliente.post(f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "DESAYUNO"})

    # Act
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "DESAYUNO"}
    )

    # Assert
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "TIEMPO_COMIDA_DUPLICADO"

    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert len(plan["dias"][0]["tiemposComida"]) == 1


async def test_agregar_receta_con_nombre_duplicado_ignorando_mayusculas_devuelve_409(
    cliente, paciente_asesorado
):
    """`TiempoComida.agregar_receta` compara nombres en minúsculas."""
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)
    await cliente.post(f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "DESAYUNO"})
    receta = {
        "nombre": "Avena con frutas",
        "descripcion": "Avena cocida con banana.",
        "instrucciones": "Cocer 5 minutos.",
        "cantidad": "250",
        "unidad": "gramos",
    }
    await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos/DESAYUNO/recetas", json=receta
    )

    # Act — mismo nombre en mayúsculas
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos/DESAYUNO/recetas",
        json={**receta, "nombre": "AVENA CON FRUTAS"},
    )

    # Assert
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "RECETA_DUPLICADA"

    # Y en la base sigue habiendo una sola receta.
    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert len(plan["dias"][0]["tiemposComida"][0]["recetas"]) == 1


async def test_agregar_tiempo_comida_a_plan_finalizado_devuelve_409(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)
    await cliente.patch(f"/planes/{plan_id}/estado", json={"nuevoEstado": "FINALIZADO"})

    # Act
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "CENA"}
    )

    # Assert
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "PLAN_NO_MODIFICABLE"

    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert plan["dias"][0]["tiemposComida"] == []


async def test_vaciar_un_dia_de_un_plan_cancelado_devuelve_409(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)
    await cliente.patch(f"/planes/{plan_id}/estado", json={"nuevoEstado": "CANCELADO"})

    # Act
    respuesta = await cliente.delete(f"/planes/{plan_id}/dias/1")

    # Assert
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "PLAN_NO_MODIFICABLE"


async def test_reactivar_un_plan_finalizado_devuelve_409(cliente, paciente_asesorado):
    """FINALIZADO es un estado terminal: no admite ninguna transición."""
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)
    await cliente.patch(f"/planes/{plan_id}/estado", json={"nuevoEstado": "FINALIZADO"})

    # Act
    respuesta = await cliente.patch(
        f"/planes/{plan_id}/estado", json={"nuevoEstado": "ACTIVO"}
    )

    # Assert
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "TRANSICION_ESTADO_INVALIDA"

    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert plan["estado"] == "FINALIZADO"


# ---------------------------------------------------------------------------
# 400 — datos que violan una regla de negocio o el contrato de la API (nunca 422)
# ---------------------------------------------------------------------------


async def test_agregar_tiempo_comida_fuera_de_la_duracion_devuelve_400(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado, duracion_dias=15)

    # Act
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/16/tiempos", json={"tipo": "CENA"}
    )

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "DIA_FUERA_DE_DURACION"

    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert len(plan["dias"]) == 15


async def test_vaciar_un_dia_fuera_de_la_duracion_devuelve_400(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado, duracion_dias=15)

    # Act
    respuesta = await cliente.delete(f"/planes/{plan_id}/dias/16")

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "DIA_FUERA_DE_DURACION"


async def test_crear_plan_con_duracion_no_permitida_devuelve_400(
    cliente, paciente_asesorado
):
    """`DuracionPlan` solo admite 15 o 30 días; el ValueError se mapea a 400."""
    # Arrange
    paciente_id = await paciente_asesorado()
    cuerpo = cuerpo_plan(paciente_id, duracion_dias=20)

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo)

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "VALOR_INVALIDO"

    # Nada se guardó: el paciente sigue sin ningún plan.
    assert (await cliente.get(f"/planes/paciente/{paciente_id}")).json() == []


async def test_crear_plan_con_recomendacion_vacia_devuelve_400(
    cliente, paciente_asesorado
):
    # Arrange
    cuerpo = {**cuerpo_plan(await paciente_asesorado()), "recomendacionTexto": "   "}

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo)

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "VALOR_INVALIDO"


async def test_crear_plan_sin_paciente_id_devuelve_400_de_validacion(
    cliente, paciente_asesorado
):
    """Este 400 no lo produce el dominio, sino la validación de Pydantic."""
    # Arrange
    cuerpo = cuerpo_plan(await paciente_asesorado())
    del cuerpo["pacienteId"]

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo)

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "SOLICITUD_INVALIDA"
    # D2.1: el campo en camelCase y sin el texto de Pydantic
    assert (
        respuesta.json()["mensaje"] == "El campo 'pacienteId' no tiene un valor válido."
    )


async def test_agregar_tiempo_comida_de_tipo_inexistente_devuelve_400(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)

    # Act — "BRUNCH" no pertenece al enum TipoTiempoComida
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "BRUNCH"}
    )

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "SOLICITUD_INVALIDA"


# ---------------------------------------------------------------------------
# I-P8 — el plan es el producto de un asesoramiento contratado (R-4)
# ---------------------------------------------------------------------------


async def test_crear_plan_sin_asesoramiento_devuelve_400_y_no_lo_persiste(cliente):
    # Arrange — ningún servicio.contratado (ASESORAMIENTO) llegó para este paciente
    paciente_id = str(uuid4())

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo_plan(paciente_id))

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "ASESORAMIENTO_NO_HABILITADO"
    assert (await cliente.get(f"/planes/paciente/{paciente_id}")).json() == []


async def test_crear_plan_con_el_asesoramiento_cancelado_devuelve_400(
    cliente, fabrica_sesion
):
    # Arrange — servicio.contratado y después contrato.cancelado del mismo contrato
    paciente_id, contrato_id = str(uuid4()), str(uuid4())
    async with fabrica_sesion() as sesion:
        await servicio_contratado(
            sesion,
            {
                "contratoId": contrato_id,
                "pacienteId": paciente_id,
                "tipoServicio": "ASESORAMIENTO",
                "fechaInicio": "2026-01-01",
            },
        )
        await sesion.flush()
        await contrato_cancelado(sesion, {"contratoId": contrato_id})
        await sesion.commit()

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo_plan(paciente_id))

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "ASESORAMIENTO_NO_HABILITADO"
    assert (await cliente.get(f"/planes/paciente/{paciente_id}")).json() == []


async def test_crear_plan_desde_plantilla_sin_asesoramiento_devuelve_400(cliente):
    # Arrange
    plantilla_id = (
        await cliente.post(
            "/plantillas",
            json={"nombre": f"Base {uuid4()}", "descripcion": "x", "duracionDias": 15},
        )
    ).json()["id"]
    paciente_id = str(uuid4())
    cuerpo = {**cuerpo_plan(paciente_id), "plantillaId": plantilla_id}
    del cuerpo["duracionDias"]

    # Act
    respuesta = await cliente.post("/planes/desde-plantilla", json=cuerpo)

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "ASESORAMIENTO_NO_HABILITADO"
    assert (await cliente.get(f"/planes/paciente/{paciente_id}")).json() == []


async def test_crear_plan_con_la_cancelacion_llegada_antes_que_el_contrato_devuelve_400(
    cliente, fabrica_sesion
):
    # Arrange — M3: servicio.contratado falló una vez y volvió a la cola detrás de contrato.cancelado
    paciente_id, contrato_id = str(uuid4()), str(uuid4())
    async with fabrica_sesion() as sesion:
        await contrato_cancelado(
            sesion,
            {
                "contratoId": contrato_id,
                "pacienteId": paciente_id,
                "tipoServicio": "ASESORAMIENTO",
            },
        )
        await sesion.flush()
        await servicio_contratado(
            sesion,
            {
                "contratoId": contrato_id,
                "pacienteId": paciente_id,
                "tipoServicio": "ASESORAMIENTO",
                "fechaInicio": "2026-01-01",
            },
        )
        await sesion.commit()

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo_plan(paciente_id))

    # Assert — la cancelación es terminal: el contrato tardío no reabre el asesoramiento
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "ASESORAMIENTO_NO_HABILITADO"
    assert (await cliente.get(f"/planes/paciente/{paciente_id}")).json() == []
