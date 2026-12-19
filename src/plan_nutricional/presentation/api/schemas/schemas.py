from datetime import date, datetime
from typing import Annotated
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from plan_nutricional.domain.model.enums import EstadoPlan, TipoTiempoComida

# D2: los límites reflejan las columnas (VARCHAR y NUMERIC) para que un valor que no cabe
# sea un 400 de validación y no un error de la base. NUMERIC(10,2) admite hasta 99 999 999.99
# y NUMERIC(10,3) hasta 9 999 999.999.
Nombre = Annotated[str, Field(max_length=200)]
Unidad = Annotated[str, Field(max_length=50)]
Macro = Annotated[Decimal, Field(lt=Decimal("100000000"), allow_inf_nan=False)]
Cantidad = Annotated[Decimal, Field(lt=Decimal("10000000"), allow_inf_nan=False)]


class ModeloEntrada(BaseModel):
    """Cuerpo de una petición: solo acepta los nombres en camelCase (A5)."""

    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=False, validate_by_alias=True
    )


class ModeloSalida(BaseModel):
    """Cuerpo de una respuesta: se construye por nombre de atributo y se serializa en camelCase.

    Los eventos de integración no pasan por aquí: siguen en snake_case (M7).
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
    )


# ---- Shared ----


class NecesidadNutricionalRequest(ModeloEntrada):
    calorias: Macro
    proteinas: Macro
    grasas: Macro
    carbohidratos: Macro


class NecesidadNutricionalResponse(ModeloSalida):
    calorias: Decimal
    proteinas: Decimal
    grasas: Decimal
    carbohidratos: Decimal


# ---- Recetas ----


class AgregarRecetaRequest(ModeloEntrada):
    nombre: Nombre
    descripcion: str
    instrucciones: str
    cantidad: Cantidad
    unidad: Unidad


class RecetaResponse(ModeloSalida):
    id: UUID
    nombre: str
    descripcion: str
    instrucciones: str
    cantidad: Decimal
    unidad: str


# ---- Tiempos de comida ----


class AgregarTiempoComidaRequest(ModeloEntrada):
    tipo: TipoTiempoComida


class TiempoComidaResponse(ModeloSalida):
    id: UUID
    tipo: TipoTiempoComida
    recetas: list[RecetaResponse]


# ---- Días ----


class PlanDiaResponse(ModeloSalida):
    id: UUID
    numero_dia: int
    tiempos_comida: list[TiempoComidaResponse]


# ---- Planes ----


class CrearPlanRequest(ModeloEntrada):
    paciente_id: UUID
    fecha_inicio: date
    duracion_dias: int
    necesidad: NecesidadNutricionalRequest
    recomendacion_texto: str


class PlanResponse(ModeloSalida):
    id: UUID
    paciente_id: UUID
    fecha_inicio: date
    fecha_fin: date
    estado: EstadoPlan
    duracion_dias: int
    necesidad: NecesidadNutricionalResponse
    recomendacion_texto: str
    dias: list[PlanDiaResponse]
    fecha_creacion: datetime | None
    fecha_modificacion: datetime | None


class ModificarRecomendacionRequest(ModeloEntrada):
    texto: str


class CambiarEstadoPlanRequest(ModeloEntrada):
    nuevo_estado: EstadoPlan


class AgregarRecetaDesdeCatalogoRequest(ModeloEntrada):
    receta_catalogo_id: UUID
    cantidad: Cantidad | None = None
    unidad: Unidad | None = None


# ---- Catálogo de recetas ----


class CrearRecetaCatalogoRequest(ModeloEntrada):
    nombre: Nombre
    descripcion: str
    instrucciones: str
    cantidad: Cantidad
    unidad: Unidad


class ActualizarRecetaCatalogoRequest(ModeloEntrada):
    nombre: Nombre
    descripcion: str
    instrucciones: str
    cantidad: Cantidad
    unidad: Unidad


class RecetaCatalogoResponse(ModeloSalida):
    id: UUID
    nombre: str
    descripcion: str
    instrucciones: str
    cantidad: Decimal
    unidad: str
    activa: bool
    fecha_creacion: datetime | None
    fecha_modificacion: datetime | None


# ---- Plantillas de plan ----


class CrearPlantillaRequest(ModeloEntrada):
    nombre: Nombre
    descripcion: str
    duracion_dias: int


class AgregarPlantillaDiaRequest(ModeloEntrada):
    numero_dia: int


class AgregarPlantillaTiempoComidaRequest(ModeloEntrada):
    tipo: TipoTiempoComida


class AgregarPlantillaRecetaRequest(ModeloEntrada):
    receta_catalogo_id: UUID
    cantidad: Cantidad
    unidad: Unidad


class PlantillaRecetaResponse(ModeloSalida):
    id: UUID
    receta_catalogo_id: UUID
    cantidad: Decimal
    unidad: str


class PlantillaTiempoComidaResponse(ModeloSalida):
    id: UUID
    tipo: TipoTiempoComida
    recetas: list[PlantillaRecetaResponse]


class PlantillaDiaResponse(ModeloSalida):
    id: UUID
    numero_dia: int
    tiempos_comida: list[PlantillaTiempoComidaResponse]


class PlantillaResponse(ModeloSalida):
    id: UUID
    nombre: str
    descripcion: str
    duracion_dias: int
    dias: list[PlantillaDiaResponse]
    fecha_creacion: datetime | None
    fecha_modificacion: datetime | None


class CrearPlanDesdePlantillaRequest(ModeloEntrada):
    plantilla_id: UUID
    paciente_id: UUID
    fecha_inicio: date
    necesidad: NecesidadNutricionalRequest
    recomendacion_texto: str
