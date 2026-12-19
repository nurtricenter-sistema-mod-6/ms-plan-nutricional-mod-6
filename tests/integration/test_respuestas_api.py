"""A5: toda escritura responde 200 con el recurso tal como lo devuelve su GET.

Ni 201 ni 204: el cliente no necesita una segunda petición para ver el efecto de la
primera. Cada test compara el cuerpo de la escritura con el GET del agregado padre
(plan, receta de catálogo o plantilla) que la sigue: si difieren, la escritura devolvió
un estado distinto del guardado.
"""

from uuid import uuid4

import pytest

from tests.integration.test_planes_api_flujo_correcto import cuerpo_plan

pytestmark = pytest.mark.integration

RECETA = {
    "nombre": "Avena con frutas",
    "descripcion": "Desayuno alto en fibra",
    "instrucciones": "Mezclar y servir",
    "cantidad": "250",
    "unidad": "g",
}


async def _assert_igual_a_su_get(cliente, respuesta, ruta_get: str) -> dict:
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json() == (await cliente.get(ruta_get)).json()
    return respuesta.json()


async def _crear_plan(cliente, paciente_asesorado) -> str:
    respuesta = await cliente.post(
        "/planes", json=cuerpo_plan(await paciente_asesorado())
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["id"]


async def _plan_con_desayuno(cliente, paciente_asesorado) -> str:
    plan_id = await _crear_plan(cliente, paciente_asesorado)
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "DESAYUNO"}
    )
    assert respuesta.status_code == 200, respuesta.text
    return plan_id


async def _crear_receta_catalogo(cliente) -> str:
    respuesta = await cliente.post(
        "/catalogo-recetas", json={**RECETA, "nombre": f"Receta {uuid4()}"}
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["id"]


async def _crear_plantilla(cliente) -> str:
    cuerpo = {
        "nombre": f"Plantilla {uuid4()}",
        "descripcion": "Base",
        "duracionDias": 15,
    }
    respuesta = await cliente.post("/plantillas", json=cuerpo)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["id"]


async def _plantilla_con_desayuno(cliente) -> str:
    plantilla_id = await _crear_plantilla(cliente)
    for ruta, cuerpo in (
        (f"/plantillas/{plantilla_id}/dias", {"numeroDia": 1}),
        (f"/plantillas/{plantilla_id}/dias/1/tiempos", {"tipo": "DESAYUNO"}),
    ):
        respuesta = await cliente.post(ruta, json=cuerpo)
        assert respuesta.status_code == 200, respuesta.text
    return plantilla_id


# ---------------------------------------------------------------------------
# Planes
# ---------------------------------------------------------------------------


async def test_crear_plan_responde_200_con_el_plan_de_su_get(
    cliente, paciente_asesorado
):
    # Act
    respuesta = await cliente.post(
        "/planes", json=cuerpo_plan(await paciente_asesorado())
    )

    # Assert
    await _assert_igual_a_su_get(
        cliente, respuesta, f"/planes/{respuesta.json()['id']}"
    )


async def test_crear_plan_desde_plantilla_responde_200_con_el_plan_de_su_get(
    cliente, paciente_asesorado
):
    # Arrange
    plantilla_id = await _crear_plantilla(cliente)
    cuerpo = {**cuerpo_plan(await paciente_asesorado()), "plantillaId": plantilla_id}
    del cuerpo["duracionDias"]

    # Act
    respuesta = await cliente.post("/planes/desde-plantilla", json=cuerpo)

    # Assert
    await _assert_igual_a_su_get(
        cliente, respuesta, f"/planes/{respuesta.json()['id']}"
    )


async def test_modificar_la_recomendacion_responde_el_plan_actualizado(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.patch(
        f"/planes/{plan_id}/recomendacion", json={"texto": "Más fibra."}
    )

    # Assert
    cuerpo = await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")
    assert cuerpo["recomendacionTexto"] == "Más fibra."


async def test_cambiar_el_estado_responde_el_plan_actualizado(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.patch(
        f"/planes/{plan_id}/estado", json={"nuevoEstado": "CANCELADO"}
    )

    # Assert
    cuerpo = await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")
    assert cuerpo["estado"] == "CANCELADO"


async def test_agregar_un_tiempo_de_comida_responde_el_plan_actualizado(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "CENA"}
    )

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")


async def test_eliminar_un_tiempo_de_comida_responde_el_plan_actualizado(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _plan_con_desayuno(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.delete(f"/planes/{plan_id}/dias/1/tiempos/DESAYUNO")

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")


async def test_vaciar_un_dia_responde_el_plan_actualizado(cliente, paciente_asesorado):
    # Arrange
    plan_id = await _plan_con_desayuno(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.delete(f"/planes/{plan_id}/dias/1")

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")


async def test_agregar_una_receta_responde_el_plan_actualizado(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _plan_con_desayuno(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos/DESAYUNO/recetas", json=RECETA
    )

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")


async def test_eliminar_una_receta_responde_el_plan_actualizado(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _plan_con_desayuno(cliente, paciente_asesorado)
    recetas = f"/planes/{plan_id}/dias/1/tiempos/DESAYUNO/recetas"
    plan = (await cliente.post(recetas, json=RECETA)).json()
    receta_id = plan["dias"][0]["tiemposComida"][0]["recetas"][0]["id"]

    # Act
    respuesta = await cliente.delete(f"{recetas}/{receta_id}")

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")


async def test_agregar_una_receta_desde_el_catalogo_responde_el_plan_actualizado(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id = await _plan_con_desayuno(cliente, paciente_asesorado)
    receta_catalogo_id = await _crear_receta_catalogo(cliente)

    # Act
    respuesta = await cliente.post(
        f"/planes/{plan_id}/dias/1/tiempos/DESAYUNO/recetas/desde-catalogo",
        json={"recetaCatalogoId": receta_catalogo_id},
    )

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/planes/{plan_id}")


# ---------------------------------------------------------------------------
# Catálogo de recetas
# ---------------------------------------------------------------------------


async def test_crear_una_receta_de_catalogo_responde_200_con_la_receta_de_su_get(
    cliente,
):
    # Act
    respuesta = await cliente.post(
        "/catalogo-recetas", json={**RECETA, "nombre": f"Receta {uuid4()}"}
    )

    # Assert
    await _assert_igual_a_su_get(
        cliente, respuesta, f"/catalogo-recetas/{respuesta.json()['id']}"
    )


@pytest.mark.parametrize(
    ("accion", "activa"), [("desactivar", False), ("activar", True)]
)
async def test_activar_o_desactivar_una_receta_responde_la_receta_actualizada(
    cliente, accion, activa
):
    # Arrange
    receta_id = await _crear_receta_catalogo(cliente)
    if activa:
        await cliente.patch(f"/catalogo-recetas/{receta_id}/desactivar")

    # Act
    respuesta = await cliente.patch(f"/catalogo-recetas/{receta_id}/{accion}")

    # Assert
    cuerpo = await _assert_igual_a_su_get(
        cliente, respuesta, f"/catalogo-recetas/{receta_id}"
    )
    assert cuerpo["activa"] is activa


# ---------------------------------------------------------------------------
# Plantillas
# ---------------------------------------------------------------------------


async def test_crear_una_plantilla_responde_200_con_la_plantilla_de_su_get(cliente):
    # Act
    respuesta = await cliente.post(
        "/plantillas",
        json={
            "nombre": f"Plantilla {uuid4()}",
            "descripcion": "Base",
            "duracionDias": 15,
        },
    )

    # Assert
    await _assert_igual_a_su_get(
        cliente, respuesta, f"/plantillas/{respuesta.json()['id']}"
    )


async def test_agregar_un_dia_a_la_plantilla_responde_la_plantilla_actualizada(cliente):
    # Arrange
    plantilla_id = await _crear_plantilla(cliente)

    # Act
    respuesta = await cliente.post(
        f"/plantillas/{plantilla_id}/dias", json={"numeroDia": 2}
    )

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/plantillas/{plantilla_id}")


async def test_eliminar_un_dia_de_la_plantilla_responde_la_plantilla_actualizada(
    cliente,
):
    # Arrange
    plantilla_id = await _plantilla_con_desayuno(cliente)

    # Act
    respuesta = await cliente.delete(f"/plantillas/{plantilla_id}/dias/1")

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/plantillas/{plantilla_id}")


async def test_agregar_un_tiempo_a_la_plantilla_responde_la_plantilla_actualizada(
    cliente,
):
    # Arrange
    plantilla_id = await _plantilla_con_desayuno(cliente)

    # Act
    respuesta = await cliente.post(
        f"/plantillas/{plantilla_id}/dias/1/tiempos", json={"tipo": "CENA"}
    )

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/plantillas/{plantilla_id}")


async def test_eliminar_un_tiempo_de_la_plantilla_responde_la_plantilla_actualizada(
    cliente,
):
    # Arrange
    plantilla_id = await _plantilla_con_desayuno(cliente)

    # Act
    respuesta = await cliente.delete(
        f"/plantillas/{plantilla_id}/dias/1/tiempos/DESAYUNO"
    )

    # Assert
    await _assert_igual_a_su_get(cliente, respuesta, f"/plantillas/{plantilla_id}")


async def test_agregar_y_eliminar_una_receta_de_la_plantilla_responden_la_plantilla(
    cliente,
):
    # Arrange
    plantilla_id = await _plantilla_con_desayuno(cliente)
    receta_catalogo_id = await _crear_receta_catalogo(cliente)
    recetas = f"/plantillas/{plantilla_id}/dias/1/tiempos/DESAYUNO/recetas"

    # Act
    agregada = await cliente.post(
        recetas,
        json={"recetaCatalogoId": receta_catalogo_id, "cantidad": "100", "unidad": "g"},
    )
    cuerpo = await _assert_igual_a_su_get(
        cliente, agregada, f"/plantillas/{plantilla_id}"
    )
    receta_id = cuerpo["dias"][0]["tiemposComida"][0]["recetas"][0]["id"]
    eliminada = await cliente.delete(f"{recetas}/{receta_id}")

    # Assert
    await _assert_igual_a_su_get(cliente, eliminada, f"/plantillas/{plantilla_id}")


# ---------------------------------------------------------------------------
# camelCase en HTTP (A5); los eventos siguen en snake_case (M7)
# ---------------------------------------------------------------------------


async def test_un_cuerpo_en_snake_case_se_rechaza_con_el_campo_en_camel_case(cliente):
    # Arrange
    cuerpo = {
        "paciente_id": str(uuid4()),
        "fecha_inicio": "2026-01-01",
        "duracion_dias": 15,
        "necesidad": {
            "calorias": "2000",
            "proteinas": "120",
            "grasas": "60",
            "carbohidratos": "250",
        },
        "recomendacion_texto": "Dieta hipocalórica.",
    }

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo)

    # Assert
    assert respuesta.status_code == 400
    assert respuesta.json() == {
        "codigo": "SOLICITUD_INVALIDA",
        "mensaje": "El campo 'pacienteId' no tiene un valor válido.",
    }


async def test_la_respuesta_usa_los_nombres_en_camel_case(cliente, paciente_asesorado):
    # Act
    plan = (
        await cliente.post("/planes", json=cuerpo_plan(await paciente_asesorado()))
    ).json()

    # Assert
    assert {
        "pacienteId",
        "fechaInicio",
        "fechaFin",
        "duracionDias",
        "recomendacionTexto",
    } <= set(plan)
    assert "paciente_id" not in plan
