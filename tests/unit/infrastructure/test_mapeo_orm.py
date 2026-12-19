"""Mapeo dominio ↔ ORM de los repositorios, como funciones puras (sin sesión ni base).

Las funciones `_x_to_orm` / `_x_from_orm` construyen objetos ORM en memoria: no hacen I/O.
Lo que se verifica aquí es que la jerarquía viaja completa en ambos sentidos y que las
fechas de auditoría (D8) vuelven al dominio. Que el SQL sea correcto lo cubren las
pruebas de integración.
"""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from plan_nutricional.domain.model import TipoTiempoComida
from plan_nutricional.infrastructure.persistence.orm_models import (
    PlanNutricionalORM,
    PlantillaPlanORM,
    RecetaCatalogoORM,
)
from plan_nutricional.infrastructure.persistence.plan_repository_impl import (
    _plan_dia_to_orm,
    _plan_from_orm,
)
from plan_nutricional.infrastructure.persistence.plantilla_plan_repository_impl import (
    _plantilla_dia_to_orm,
    _plantilla_from_orm,
)
from plan_nutricional.infrastructure.persistence.receta_catalogo_repository_impl import (
    _receta_catalogo_from_orm,
)

CREACION = datetime(2026, 3, 10, 13, 0, tzinfo=timezone.utc)
MODIFICACION = datetime(2026, 3, 11, 13, 0, tzinfo=timezone.utc)


def test_un_plan_con_su_jerarquia_pasa_al_orm_y_vuelve_al_dominio_sin_perder_datos(
    construir_plan,
):
    # Arrange
    plan = construir_plan()
    plan.agregar_tiempo_comida(2, TipoTiempoComida.ALMUERZO)
    receta = plan.agregar_receta(
        2, TipoTiempoComida.ALMUERZO, "Sopa", "d", "Hervir", Decimal("300"), "ml"
    )
    fila = PlanNutricionalORM(
        id=plan.id,
        paciente_id=plan.paciente_id,
        fecha_inicio=plan.fecha_inicio,
        fecha_fin=plan.fecha_fin,
        estado=plan.estado.value,
        duracion_dias=plan.duracion.dias,
        necesidad_calorias=plan.necesidad.calorias,
        necesidad_proteinas=plan.necesidad.proteinas,
        necesidad_grasas=plan.necesidad.grasas,
        necesidad_carbohidratos=plan.necesidad.carbohidratos,
        recomendacion_texto=plan.recomendacion.texto,
        fecha_creacion=CREACION,
        fecha_modificacion=MODIFICACION,
    )
    fila.dias = [_plan_dia_to_orm(d) for d in plan.dias]

    # Act
    reconstruido = _plan_from_orm(fila)

    # Assert
    assert reconstruido.id == plan.id
    assert [d.numero_dia for d in reconstruido.dias] == list(range(1, 16))
    tiempo = reconstruido.dias[1].tiempos_comida[0]
    assert tiempo.tipo is TipoTiempoComida.ALMUERZO
    assert tiempo.recetas[0].id == receta.id
    assert tiempo.recetas[0].porcion.cantidad == Decimal("300")
    assert reconstruido.necesidad == plan.necesidad
    assert reconstruido.fecha_creacion == CREACION
    assert reconstruido.fecha_modificacion == MODIFICACION


def test_una_plantilla_con_su_jerarquia_pasa_al_orm_y_vuelve_al_dominio(
    construir_plantilla,
):
    # Arrange
    plantilla = construir_plantilla()
    plantilla.agregar_dia(1)
    plantilla.agregar_tiempo_comida(1, TipoTiempoComida.CENA)
    receta_catalogo_id = uuid4()
    plantilla.agregar_receta(
        1, TipoTiempoComida.CENA, receta_catalogo_id, Decimal("150"), "g"
    )
    fila = PlantillaPlanORM(
        id=plantilla.id,
        nombre=plantilla.nombre,
        descripcion=plantilla.descripcion,
        duracion_dias=plantilla.duracion.dias,
        fecha_creacion=CREACION,
        fecha_modificacion=MODIFICACION,
    )
    fila.dias = [_plantilla_dia_to_orm(d) for d in plantilla.dias]

    # Act
    reconstruida = _plantilla_from_orm(fila)

    # Assert
    assert reconstruida.nombre == plantilla.nombre
    assert [d.numero_dia for d in reconstruida.dias] == [1]
    receta = reconstruida.dias[0].tiempos_comida[0].recetas[0]
    assert receta.receta_catalogo_id == receta_catalogo_id
    assert receta.porcion.cantidad == Decimal("150")
    assert reconstruida.fecha_creacion == CREACION
    assert reconstruida.fecha_modificacion == MODIFICACION


def test_una_receta_de_catalogo_vuelve_del_orm_con_su_porcion_y_sus_fechas():
    # Arrange
    fila = RecetaCatalogoORM(
        id=uuid4(),
        nombre="Avena",
        descripcion="d",
        instrucciones="i",
        porcion_cantidad=Decimal("250.000"),
        porcion_unidad="g",
        activa=False,
        fecha_creacion=CREACION,
        fecha_modificacion=MODIFICACION,
    )

    # Act
    receta = _receta_catalogo_from_orm(fila)

    # Assert
    assert receta.porcion_default.cantidad == Decimal("250.000")
    assert receta.activa is False
    assert receta.fecha_creacion == CREACION
    assert receta.fecha_modificacion == MODIFICACION
