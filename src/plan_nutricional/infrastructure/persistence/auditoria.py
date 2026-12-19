"""Fechas de auditoría (D8): `fecha_creacion` y `fecha_modificacion` las fija la persistencia.

Mismo patrón que ms-catering: un `before_flush` de SQLAlchemy las pone con el reloj del
negocio (America/La_Paz, -04:00), nunca un handler. Las tres raíces de agregado las tienen
(planes, recetas del catálogo y plantillas). Las filas hijas (días, tiempos de comida y
recetas) son parte de su agregado: si una se crea, cambia o se borra, se mueve la fecha de
modificación de la raíz dueña. Guardar sin cambios no mueve ninguna fecha.
"""

from sqlalchemy import event, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.util import identity_key

from plan_nutricional.application.reloj import Reloj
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
from plan_nutricional.infrastructure.reloj import RelojSistema

_RAICES = (PlanNutricionalORM, RecetaCatalogoORM, PlantillaPlanORM)

_reloj: Reloj = RelojSistema()


def usar_reloj(reloj: Reloj) -> Reloj:
    """Cambia el reloj de la auditoría (los tests fijan uno) y devuelve el anterior."""
    global _reloj
    anterior, _reloj = _reloj, reloj
    return anterior


def _en_sesion(session: Session, clase, id_):
    return (
        session.identity_map.get(identity_key(clase, id_)) if id_ is not None else None
    )


def _dueno(session: Session, fila):
    """(clase de la raíz, id de la raíz, consulta del id si no está en la sesión) de una fila hija."""
    if isinstance(fila, PlanDiaORM):
        return PlanNutricionalORM, fila.plan_id, None
    if isinstance(fila, TiempoComidaORM):
        dia = _en_sesion(session, PlanDiaORM, fila.plan_dia_id)
        if dia is not None:
            return PlanNutricionalORM, dia.plan_id, None
        return (
            PlanNutricionalORM,
            None,
            select(PlanDiaORM.plan_id).where(PlanDiaORM.id == fila.plan_dia_id),
        )
    if isinstance(fila, RecetaORM):
        tiempo = _en_sesion(session, TiempoComidaORM, fila.tiempo_comida_id)
        if tiempo is not None:
            return _dueno(session, tiempo)
        return (
            PlanNutricionalORM,
            None,
            (
                select(PlanDiaORM.plan_id)
                .join(TiempoComidaORM, TiempoComidaORM.plan_dia_id == PlanDiaORM.id)
                .where(TiempoComidaORM.id == fila.tiempo_comida_id)
            ),
        )
    if isinstance(fila, PlantillaDiaORM):
        return PlantillaPlanORM, fila.plantilla_id, None
    if isinstance(fila, PlantillaTiempoComidaORM):
        dia = _en_sesion(session, PlantillaDiaORM, fila.plantilla_dia_id)
        if dia is not None:
            return PlantillaPlanORM, dia.plantilla_id, None
        return (
            PlantillaPlanORM,
            None,
            select(PlantillaDiaORM.plantilla_id).where(
                PlantillaDiaORM.id == fila.plantilla_dia_id
            ),
        )
    if isinstance(fila, PlantillaRecetaORM):
        tiempo = _en_sesion(session, PlantillaTiempoComidaORM, fila.tiempo_comida_id)
        if tiempo is not None:
            return _dueno(session, tiempo)
        return (
            PlantillaPlanORM,
            None,
            (
                select(PlantillaDiaORM.plantilla_id)
                .join(
                    PlantillaTiempoComidaORM,
                    PlantillaTiempoComidaORM.plantilla_dia_id == PlantillaDiaORM.id,
                )
                .where(PlantillaTiempoComidaORM.id == fila.tiempo_comida_id)
            ),
        )
    return None


_HIJAS = (
    PlanDiaORM,
    TiempoComidaORM,
    RecetaORM,
    PlantillaDiaORM,
    PlantillaTiempoComidaORM,
    PlantillaRecetaORM,
)


def _tocar_dueno(session: Session, clase, id_, consulta, ahora) -> None:
    dueno = _en_sesion(session, clase, id_)
    if dueno is not None:
        dueno.fecha_modificacion = ahora
        return
    # El dueño no está cargado en la sesión: se actualiza en la base dentro del mismo flush.
    destino = (
        clase.id == id_ if consulta is None else clase.id == consulta.scalar_subquery()
    )
    session.execute(update(clase).where(destino).values(fecha_modificacion=ahora))


@event.listens_for(Session, "before_flush")
def _auditar(session: Session, _contexto, _instancias) -> None:
    ahora = _reloj.ahora()
    duenos: list[tuple] = []

    for fila in session.new:
        if isinstance(fila, _RAICES):
            fila.fecha_creacion = fila.fecha_creacion or ahora
            fila.fecha_modificacion = ahora
        elif isinstance(fila, _HIJAS):
            duenos.append(_dueno(session, fila))

    for fila in session.dirty:
        if not session.is_modified(fila, include_collections=False):
            continue
        if isinstance(fila, _RAICES):
            fila.fecha_modificacion = ahora
        elif isinstance(fila, _HIJAS):
            duenos.append(_dueno(session, fila))

    for fila in session.deleted:
        if isinstance(fila, _HIJAS):
            duenos.append(_dueno(session, fila))

    vistos: set[tuple] = set()
    for clase, id_, consulta in duenos:
        if id_ is not None:
            if (clase, id_) in vistos:
                continue
            vistos.add((clase, id_))
        _tocar_dueno(session, clase, id_, consulta, ahora)
