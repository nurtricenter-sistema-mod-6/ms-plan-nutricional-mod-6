from datetime import date, datetime
from typing import Annotated
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

# S19: los límites reflejan las columnas (VARCHAR y NUMERIC) para que un valor que no cabe
# sea un 400 de validación y no un error de la base. NUMERIC(10,2) admite hasta 99 999 999.99
# y NUMERIC(10,3) hasta 9 999 999.999.
Nombre = Annotated[str, Field(max_length=200)]
Unidad = Annotated[str, Field(max_length=50)]
Macro = Annotated[Decimal, Field(lt=Decimal("100000000"), allow_inf_nan=False)]
Cantidad = Annotated[Decimal, Field(lt=Decimal("10000000"), allow_inf_nan=False)]

from plan_nutricional.domain.model.enums import EstadoPlan, TipoTiempoComida


# ---- Shared ----

class NecesidadNutricionalRequest(BaseModel):
    calorias: Macro
    proteinas: Macro
    grasas: Macro
    carbohidratos: Macro


class NecesidadNutricionalResponse(BaseModel):
    calorias: Decimal
    proteinas: Decimal
    grasas: Decimal
    carbohidratos: Decimal


# ---- Recetas ----

class AgregarRecetaRequest(BaseModel):
    nombre: Nombre
    descripcion: str
    instrucciones: str
    cantidad: Cantidad
    unidad: Unidad


class RecetaResponse(BaseModel):
    id: UUID
    nombre: str
    descripcion: str
    instrucciones: str
    cantidad: Decimal
    unidad: str


# ---- Tiempos de comida ----

class AgregarTiempoComidaRequest(BaseModel):
    tipo: TipoTiempoComida


class TiempoComidaResponse(BaseModel):
    id: UUID
    tipo: TipoTiempoComida
    recetas: list[RecetaResponse]


# ---- Días ----

class PlanDiaResponse(BaseModel):
    id: UUID
    numero_dia: int
    tiempos_comida: list[TiempoComidaResponse]


# ---- Planes ----

class CrearPlanRequest(BaseModel):
    paciente_id: UUID
    fecha_inicio: date
    duracion_dias: int
    necesidad: NecesidadNutricionalRequest
    recomendacion_texto: str


class PlanResponse(BaseModel):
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


class ModificarRecomendacionRequest(BaseModel):
    texto: str


class CambiarEstadoPlanRequest(BaseModel):
    nuevo_estado: EstadoPlan


class AgregarRecetaDesdeCatalogoRequest(BaseModel):
    receta_catalogo_id: UUID
    cantidad: Cantidad | None = None
    unidad: Unidad | None = None


# ---- Catálogo de recetas ----

class CrearRecetaCatalogoRequest(BaseModel):
    nombre: Nombre
    descripcion: str
    instrucciones: str
    cantidad: Cantidad
    unidad: Unidad


class ActualizarRecetaCatalogoRequest(BaseModel):
    nombre: Nombre
    descripcion: str
    instrucciones: str
    cantidad: Cantidad
    unidad: Unidad


class RecetaCatalogoResponse(BaseModel):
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

class CrearPlantillaRequest(BaseModel):
    nombre: Nombre
    descripcion: str
    duracion_dias: int


class AgregarPlantillaDiaRequest(BaseModel):
    numero_dia: int


class AgregarPlantillaTiempoComidaRequest(BaseModel):
    tipo: TipoTiempoComida


class AgregarPlantillaRecetaRequest(BaseModel):
    receta_catalogo_id: UUID
    cantidad: Cantidad
    unidad: Unidad


class PlantillaRecetaResponse(BaseModel):
    id: UUID
    receta_catalogo_id: UUID
    cantidad: Decimal
    unidad: str


class PlantillaTiempoComidaResponse(BaseModel):
    id: UUID
    tipo: TipoTiempoComida
    recetas: list[PlantillaRecetaResponse]


class PlantillaDiaResponse(BaseModel):
    id: UUID
    numero_dia: int
    tiempos_comida: list[PlantillaTiempoComidaResponse]


class PlantillaResponse(BaseModel):
    id: UUID
    nombre: str
    descripcion: str
    duracion_dias: int
    dias: list[PlantillaDiaResponse]
    fecha_creacion: datetime | None
    fecha_modificacion: datetime | None


class CrearPlanDesdePlantillaRequest(BaseModel):
    plantilla_id: UUID
    paciente_id: UUID
    fecha_inicio: date
    necesidad: NecesidadNutricionalRequest
    recomendacion_texto: str
