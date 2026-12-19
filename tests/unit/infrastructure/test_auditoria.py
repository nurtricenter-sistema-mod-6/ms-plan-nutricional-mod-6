"""Regla de las fechas de auditoría (D8) en `auditoria._auditar`, sin base de datos.

Se usa una `Session` real de SQLAlchemy **sin motor**: guarda objetos en su mapa de
identidad y calcula qué está nuevo, modificado o borrado, pero nunca hace I/O. No es un
doble: es la misma clase que usa la app. El hook se invoca directamente, como lo haría
`flush()`. El camino con la raíz fuera de la sesión (UPDATE en la base) lo cubre
`tests/integration/test_auditoria_api.py`.
"""

from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, make_transient_to_detached

from plan_nutricional.application.reloj import Reloj
from plan_nutricional.infrastructure.persistence import auditoria
from plan_nutricional.infrastructure.persistence.orm_models import (
    PlanDiaORM,
    PlanNutricionalORM,
    PlantillaDiaORM,
    PlantillaPlanORM,
    PlantillaRecetaORM,
    PlantillaTiempoComidaORM,
    RecetaCatalogoORM,
    RecetaORM,
    TiempoComidaORM,
)

ANTES = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)
AHORA = datetime(2026, 3, 10, 13, 0, tzinfo=timezone.utc)


class _RelojFijo(Reloj):
    def ahora(self) -> datetime:
        return AHORA


@pytest.fixture(autouse=True)
def reloj_fijo():
    anterior = auditoria.usar_reloj(_RelojFijo())
    yield
    auditoria.usar_reloj(anterior)


def _persistente(session: Session, fila):
    """Pone una fila en la sesión como si ya se hubiera leído de la base."""
    make_transient_to_detached(fila)
    session.add(fila)
    return fila


def _plan() -> PlanNutricionalORM:
    return PlanNutricionalORM(
        id=uuid4(),
        paciente_id=uuid4(),
        fecha_inicio=date(2026, 1, 1),
        fecha_fin=date(2026, 1, 15),
        estado="ACTIVO",
        duracion_dias=15,
        necesidad_calorias=1,
        necesidad_proteinas=1,
        necesidad_grasas=1,
        necesidad_carbohidratos=1,
        recomendacion_texto="r",
        fecha_creacion=ANTES,
        fecha_modificacion=ANTES,
    )


def _plantilla() -> PlantillaPlanORM:
    return PlantillaPlanORM(
        id=uuid4(),
        nombre="p",
        descripcion="d",
        duracion_dias=15,
        fecha_creacion=ANTES,
        fecha_modificacion=ANTES,
    )


def _auditar(session: Session) -> None:
    auditoria._auditar(session, None, None)


def test_una_raiz_nueva_recibe_creacion_y_modificacion_con_el_reloj():
    # Arrange
    session = Session()
    receta = RecetaCatalogoORM(
        id=uuid4(),
        nombre="Avena",
        descripcion="d",
        instrucciones="i",
        porcion_cantidad=1,
        porcion_unidad="g",
        activa=True,
    )
    session.add(receta)

    # Act
    _auditar(session)

    # Assert
    assert receta.fecha_creacion == AHORA
    assert receta.fecha_modificacion == AHORA


def test_una_raiz_modificada_mueve_solo_la_fecha_de_modificacion():
    # Arrange
    session = Session()
    plan = _persistente(session, _plan())
    plan.recomendacion_texto = "otra"

    # Act
    _auditar(session)

    # Assert
    assert plan.fecha_creacion == ANTES
    assert plan.fecha_modificacion == AHORA


def test_guardar_sin_cambios_no_mueve_ninguna_fecha():
    # Arrange
    session = Session()
    plan = _persistente(session, _plan())

    # Act
    _auditar(session)

    # Assert
    assert plan.fecha_modificacion == ANTES


def test_un_tiempo_de_comida_nuevo_mueve_la_modificacion_del_plan_dueno():
    # Arrange — el día y el plan están en la sesión (el repositorio carga el agregado entero)
    session = Session()
    plan = _persistente(session, _plan())
    dia = _persistente(session, PlanDiaORM(id=uuid4(), plan_id=plan.id, numero_dia=1))
    session.add(TiempoComidaORM(id=uuid4(), plan_dia_id=dia.id, tipo="CENA"))

    # Act
    _auditar(session)

    # Assert
    assert plan.fecha_modificacion == AHORA
    assert plan.fecha_creacion == ANTES


def test_una_receta_borrada_mueve_la_modificacion_del_plan_dueno():
    # Arrange
    session = Session()
    plan = _persistente(session, _plan())
    dia = _persistente(session, PlanDiaORM(id=uuid4(), plan_id=plan.id, numero_dia=1))
    tiempo = _persistente(
        session, TiempoComidaORM(id=uuid4(), plan_dia_id=dia.id, tipo="CENA")
    )
    receta = _persistente(
        session,
        RecetaORM(
            id=uuid4(),
            tiempo_comida_id=tiempo.id,
            nombre="Sopa",
            descripcion="d",
            instrucciones="i",
            porcion_cantidad=1,
            porcion_unidad="ml",
        ),
    )
    session.delete(receta)

    # Act
    _auditar(session)

    # Assert
    assert plan.fecha_modificacion == AHORA


def test_una_receta_modificada_de_una_plantilla_mueve_la_modificacion_de_la_plantilla():
    # Arrange
    session = Session()
    plantilla = _persistente(session, _plantilla())
    dia = _persistente(
        session, PlantillaDiaORM(id=uuid4(), plantilla_id=plantilla.id, numero_dia=1)
    )
    tiempo = _persistente(
        session,
        PlantillaTiempoComidaORM(id=uuid4(), plantilla_dia_id=dia.id, tipo="CENA"),
    )
    receta = _persistente(
        session,
        PlantillaRecetaORM(
            id=uuid4(),
            tiempo_comida_id=tiempo.id,
            receta_catalogo_id=uuid4(),
            porcion_cantidad=1,
            porcion_unidad="g",
        ),
    )
    receta.porcion_cantidad = 2

    # Act
    _auditar(session)

    # Assert
    assert plantilla.fecha_modificacion == AHORA
    assert plantilla.fecha_creacion == ANTES


def test_un_dia_nuevo_de_una_plantilla_mueve_la_modificacion_de_la_plantilla():
    # Arrange
    session = Session()
    plantilla = _persistente(session, _plantilla())
    session.add(PlantillaDiaORM(id=uuid4(), plantilla_id=plantilla.id, numero_dia=2))

    # Act
    _auditar(session)

    # Assert
    assert plantilla.fecha_modificacion == AHORA
