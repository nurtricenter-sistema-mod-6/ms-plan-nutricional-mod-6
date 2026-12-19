"""Fechas de auditoría (D8): `fecha_creacion` y `fecha_modificacion`.

Las fija la capa de persistencia (`infrastructure/persistence/auditoria.py`, un
`before_flush` con el reloj de La Paz), nunca un handler. Se guardan como instante
(`timestamptz`) y se devuelven en UTC-4 con `-04:00`. Un cambio en un hijo del
agregado (día, tiempo de comida, receta) mueve la `fecha_modificacion` del dueño;
guardar sin cambios no mueve nada.

El reloj de la auditoría se fija con `usar_reloj` (no hay dobles: es el reloj real
del puerto con un instante fijo) y se restaura al terminar cada test.
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from plan_nutricional.application.reloj import Reloj
from plan_nutricional.infrastructure.persistence.auditoria import usar_reloj
from tests.integration.test_planes_api_flujo_correcto import cuerpo_plan

pytestmark = pytest.mark.integration

# 13:00 UTC = 09:00 en La Paz; 15:30 UTC = 11:30 en La Paz.
INSTANTE_CREACION = datetime(2026, 3, 10, 13, 0, tzinfo=timezone.utc)
INSTANTE_CAMBIO = datetime(2026, 3, 10, 15, 30, tzinfo=timezone.utc)
CREACION_LA_PAZ = "2026-03-10T09:00:00-04:00"
CAMBIO_LA_PAZ = "2026-03-10T11:30:00-04:00"


class _RelojDeAuditoria(Reloj):
    def __init__(self) -> None:
        self.instante = INSTANTE_CREACION

    def ahora(self) -> datetime:
        return self.instante


@pytest.fixture
def reloj():
    reloj = _RelojDeAuditoria()
    anterior = usar_reloj(reloj)
    yield reloj
    usar_reloj(anterior)


async def test_crear_un_plan_devuelve_sus_fechas_de_auditoria_en_la_paz(
    cliente, reloj, paciente_asesorado
):
    # Arrange
    paciente_id = await paciente_asesorado()

    # Act
    creado = await cliente.post("/planes", json=cuerpo_plan(paciente_id))
    leido = await cliente.get(f"/planes/{creado.json()['id']}")

    # Assert — la respuesta del POST y la del GET llevan el mismo instante en -04:00
    assert creado.status_code == 200
    for cuerpo in (creado.json(), leido.json()):
        assert cuerpo["fechaCreacion"] == CREACION_LA_PAZ
        assert cuerpo["fechaModificacion"] == CREACION_LA_PAZ


@pytest.mark.parametrize(
    ("metodo", "ruta", "cuerpo"),
    [
        ("PATCH", "/recomendacion", {"texto": "Más fibra"}),
        ("POST", "/dias/2/tiempos", {"tipo": "CENA"}),
    ],
    ids=["cambio_en_el_plan", "cambio_en_un_hijo"],
)
async def test_modificar_el_plan_o_un_hijo_mueve_solo_la_fecha_de_modificacion(
    cliente,
    reloj,
    metodo,
    ruta,
    cuerpo,
    paciente_asesorado,
):
    # Arrange
    plan_id = (
        await cliente.post("/planes", json=cuerpo_plan(await paciente_asesorado()))
    ).json()["id"]
    reloj.instante = INSTANTE_CAMBIO

    # Act
    respuesta = await cliente.request(metodo, f"/planes/{plan_id}{ruta}", json=cuerpo)

    # Assert
    assert respuesta.status_code == 200
    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert plan["fechaCreacion"] == CREACION_LA_PAZ
    assert plan["fechaModificacion"] == CAMBIO_LA_PAZ


async def test_vaciar_un_dia_mueve_la_fecha_de_modificacion_del_plan(
    cliente, reloj, paciente_asesorado
):
    # Arrange — borrar filas hijas también es modificar el agregado
    plan_id = (
        await cliente.post("/planes", json=cuerpo_plan(await paciente_asesorado()))
    ).json()["id"]
    await cliente.post(f"/planes/{plan_id}/dias/3/tiempos", json={"tipo": "ALMUERZO"})
    reloj.instante = INSTANTE_CAMBIO

    # Act
    respuesta = await cliente.delete(f"/planes/{plan_id}/dias/3")

    # Assert
    assert respuesta.status_code == 200
    assert (await cliente.get(f"/planes/{plan_id}")).json()[
        "fechaModificacion"
    ] == CAMBIO_LA_PAZ


async def test_leer_un_plan_no_mueve_su_fecha_de_modificacion(
    cliente, reloj, paciente_asesorado
):
    # Arrange
    plan_id = (
        await cliente.post("/planes", json=cuerpo_plan(await paciente_asesorado()))
    ).json()["id"]
    reloj.instante = INSTANTE_CAMBIO

    # Act
    plan = (await cliente.get(f"/planes/{plan_id}")).json()

    # Assert
    assert plan["fechaModificacion"] == CREACION_LA_PAZ


async def test_la_receta_de_catalogo_lleva_sus_fechas_y_un_cambio_mueve_la_de_modificacion(
    cliente, reloj
):
    # Arrange
    cuerpo = {
        "nombre": f"Receta {uuid4()}",
        "descripcion": "d",
        "instrucciones": "i",
        "cantidad": "100",
        "unidad": "g",
    }
    creada = (await cliente.post("/catalogo-recetas", json=cuerpo)).json()
    reloj.instante = INSTANTE_CAMBIO

    # Act
    await cliente.patch(f"/catalogo-recetas/{creada['id']}/desactivar")
    leida = (await cliente.get(f"/catalogo-recetas/{creada['id']}")).json()

    # Assert
    assert creada["fechaCreacion"] == CREACION_LA_PAZ
    assert leida["fechaCreacion"] == CREACION_LA_PAZ
    assert leida["fechaModificacion"] == CAMBIO_LA_PAZ


async def test_la_plantilla_lleva_sus_fechas_y_un_dia_nuevo_mueve_la_de_modificacion(
    cliente, reloj
):
    # Arrange
    cuerpo = {
        "nombre": f"Plantilla {uuid4()}",
        "descripcion": "Base",
        "duracionDias": 15,
    }
    creada = (await cliente.post("/plantillas", json=cuerpo)).json()
    reloj.instante = INSTANTE_CAMBIO

    # Act
    await cliente.post(f"/plantillas/{creada['id']}/dias", json={"numeroDia": 1})
    leida = (await cliente.get(f"/plantillas/{creada['id']}")).json()

    # Assert
    assert creada["fechaCreacion"] == CREACION_LA_PAZ
    assert leida["fechaCreacion"] == CREACION_LA_PAZ
    assert leida["fechaModificacion"] == CAMBIO_LA_PAZ
