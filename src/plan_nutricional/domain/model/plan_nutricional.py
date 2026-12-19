from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from plan_nutricional.domain.model.enums import EstadoPlan, TipoTiempoComida
from plan_nutricional.domain.model.eventos import (
    EventoDominio,
    PlanNutricionalActualizado,
    PlanNutricionalCancelado,
    PlanNutricionalCreado,
    PlanNutricionalFinalizado,
)
from plan_nutricional.domain.model.plan_dia import PlanDia
from plan_nutricional.domain.model.value_objects import (
    DuracionPlan,
    NecesidadNutricional,
    RecomendacionNutricional,
)
from plan_nutricional.domain.exceptions.plan_exceptions import (
    DiaFueraDeDuracionError,
    DiaNoEncontradoError,
    FechaInicioFueraDeRangoError,
    IdInvalidoError,
    PlanNoModificableError,
    TransicionEstadoInvalidaError,
)

# I-P2: rango de fechas admitido, el mismo de ms-catering (I-C2). Se valida antes de
# cualquier `timedelta` para que una fecha extrema nunca llegue a OverflowError (500).
FECHA_INICIO_MINIMA = date(2000, 1, 1)
FECHA_INICIO_MAXIMA = date(2099, 12, 31)


# ---------------------------------------------------------------------------
# Aggregate Root
# ---------------------------------------------------------------------------


class PlanNutricional:
    """Aggregate Root de BC2 – Planificación Nutricional.

    Único punto de entrada para crear y modificar el plan alimenticio de un paciente.
    Controla el ciclo de vida de PlanDia → TiempoComida → Receta y protege todas
    las invariantes del agregado.

    I-P: el plan tiene siempre exactamente los días 1..N, con N la
    duración (15 o 30). `crear` los genera vacíos; no se agregan ni se borran días,
    solo se llenan o se vacían.
    """

    # ---------------------------------------------------------------------------
    # Factory
    # ---------------------------------------------------------------------------

    @classmethod
    def crear(
        cls,
        paciente_id: UUID,
        fecha_inicio: date,
        duracion: DuracionPlan,
        necesidad: NecesidadNutricional,
        recomendacion: RecomendacionNutricional,
    ) -> "PlanNutricional":
        # I-P1 (D6): el paciente es obligatorio; un UUID en ceros es un dato faltante, no un id.
        if paciente_id is None or paciente_id.int == 0:
            raise IdInvalidoError("paciente_id")
        # I-P2
        if not (FECHA_INICIO_MINIMA <= fecha_inicio <= FECHA_INICIO_MAXIMA):
            raise FechaInicioFueraDeRangoError(
                fecha_inicio, FECHA_INICIO_MINIMA, FECHA_INICIO_MAXIMA
            )
        plan_id = uuid4()
        fecha_fin = fecha_inicio + timedelta(days=duracion.dias - 1)
        instance = cls.__new__(cls)
        instance._id = plan_id
        instance._paciente_id = paciente_id
        instance._fecha_inicio = fecha_inicio
        instance._fecha_fin = fecha_fin
        instance._estado = EstadoPlan.ACTIVO
        instance._duracion = duracion
        instance._necesidad = necesidad
        instance._recomendacion = recomendacion
        instance._fecha_creacion = None
        instance._fecha_modificacion = None
        # I-P: el plan nace con sus N días, vacíos.
        instance._dias: list[PlanDia] = [
            PlanDia.crear(plan_id=plan_id, numero_dia=numero)
            for numero in range(1, duracion.dias + 1)
        ]
        instance._eventos: list[EventoDominio] = [
            PlanNutricionalCreado(plan_id=plan_id)
        ]
        return instance

    # ---------------------------------------------------------------------------
    # Constructor (para rehidratación desde el repositorio)
    # ---------------------------------------------------------------------------

    def __init__(
        self,
        id: UUID,
        paciente_id: UUID,
        fecha_inicio: date,
        fecha_fin: date,
        estado: EstadoPlan,
        duracion: DuracionPlan,
        necesidad: NecesidadNutricional,
        recomendacion: RecomendacionNutricional,
        dias: list[PlanDia],
        fecha_creacion: datetime | None = None,
        fecha_modificacion: datetime | None = None,
    ) -> None:
        self._id = id
        self._paciente_id = paciente_id
        self._fecha_inicio = fecha_inicio
        self._fecha_fin = fecha_fin
        self._estado = estado
        self._duracion = duracion
        self._necesidad = necesidad
        self._recomendacion = recomendacion
        self._dias = dias
        self._fecha_creacion = fecha_creacion
        self._fecha_modificacion = fecha_modificacion
        self._eventos: list[EventoDominio] = []

    # ---------------------------------------------------------------------------
    # Properties
    # ---------------------------------------------------------------------------

    @property
    def id(self) -> UUID:
        return self._id

    @property
    def paciente_id(self) -> UUID:
        return self._paciente_id

    @property
    def fecha_inicio(self) -> date:
        return self._fecha_inicio

    @property
    def fecha_fin(self) -> date:
        return self._fecha_fin

    @property
    def estado(self) -> EstadoPlan:
        return self._estado

    @property
    def duracion(self) -> DuracionPlan:
        return self._duracion

    @property
    def necesidad(self) -> NecesidadNutricional:
        return self._necesidad

    @property
    def recomendacion(self) -> RecomendacionNutricional:
        return self._recomendacion

    @property
    def dias(self) -> list[PlanDia]:
        return list(self._dias)

    # D8: las fija la persistencia (before_flush con el reloj de La Paz); None hasta guardar.
    @property
    def fecha_creacion(self) -> datetime | None:
        return self._fecha_creacion

    @property
    def fecha_modificacion(self) -> datetime | None:
        return self._fecha_modificacion

    @property
    def es_activo(self) -> bool:
        return self._estado == EstadoPlan.ACTIVO

    @property
    def eventos(self) -> list[EventoDominio]:
        return list(self._eventos)

    def extraer_eventos(self) -> list[EventoDominio]:
        """Devuelve los eventos pendientes y los vacía: el repositorio los pasa al outbox al guardar."""
        eventos, self._eventos = self._eventos, []
        return eventos

    # ---------------------------------------------------------------------------
    # Commands
    # ---------------------------------------------------------------------------

    def vaciar_dia(self, numero_dia: int) -> None:
        """Quita los tiempos de comida del día; el día sigue existiendo (I-P)."""
        self._verificar_modificable()
        dia = self._obtener_dia(numero_dia)
        dia.vaciar()
        self._registrar_actualizacion()

    def agregar_tiempo_comida(self, numero_dia: int, tipo: TipoTiempoComida):
        self._verificar_modificable()
        dia = self._obtener_dia(numero_dia)
        tiempo = dia.agregar_tiempo_comida(tipo)
        self._registrar_actualizacion()
        return tiempo

    def eliminar_tiempo_comida(self, numero_dia: int, tipo: TipoTiempoComida) -> None:
        self._verificar_modificable()
        dia = self._obtener_dia(numero_dia)
        dia.eliminar_tiempo_comida(tipo)
        self._registrar_actualizacion()

    def agregar_receta(
        self,
        numero_dia: int,
        tipo: TipoTiempoComida,
        nombre: str,
        descripcion: str,
        instrucciones: str,
        cantidad: Decimal,
        unidad: str,
    ):
        self._verificar_modificable()
        dia = self._obtener_dia(numero_dia)
        tiempo = dia.obtener_tiempo_comida(tipo)
        receta = tiempo.agregar_receta(
            nombre, descripcion, instrucciones, cantidad, unidad
        )
        self._registrar_actualizacion()
        return receta

    def eliminar_receta(
        self, numero_dia: int, tipo: TipoTiempoComida, receta_id: UUID
    ) -> None:
        self._verificar_modificable()
        dia = self._obtener_dia(numero_dia)
        tiempo = dia.obtener_tiempo_comida(tipo)
        tiempo.eliminar_receta(receta_id)
        self._registrar_actualizacion()

    def modificar_recomendacion(self, texto: str) -> None:
        self._verificar_modificable()
        self._recomendacion = RecomendacionNutricional(texto=texto)

    def cambiar_estado(self, nuevo_estado: EstadoPlan, hoy: date) -> None:
        """`hoy` es la fecha de negocio (America/La_Paz) que el caso de uso toma del reloj (D7)."""
        transiciones_validas: dict[EstadoPlan, set[EstadoPlan]] = {
            EstadoPlan.ACTIVO: {EstadoPlan.FINALIZADO, EstadoPlan.CANCELADO},
            EstadoPlan.FINALIZADO: set(),
            EstadoPlan.CANCELADO: set(),
        }
        if nuevo_estado not in transiciones_validas[self._estado]:
            raise TransicionEstadoInvalidaError(self._estado, nuevo_estado)
        self._estado = nuevo_estado
        if nuevo_estado == EstadoPlan.FINALIZADO:
            self._eventos.append(
                PlanNutricionalFinalizado(plan_id=self._id, fecha_fin=self._fecha_fin)
            )
        else:
            self._eventos.append(
                PlanNutricionalCancelado(plan_id=self._id, cancelado_el=hoy)
            )

    def finalizar(self, hoy: date) -> None:
        self.cambiar_estado(EstadoPlan.FINALIZADO, hoy)

    def cancelar(self, hoy: date) -> None:
        self.cambiar_estado(EstadoPlan.CANCELADO, hoy)

    # ---------------------------------------------------------------------------
    # Private helpers
    # ---------------------------------------------------------------------------

    def _registrar_actualizacion(self) -> None:
        # Un solo PlanNutricionalActualizado por guardado: lleva el plan completo, no cada cambio.
        if not any(isinstance(e, PlanNutricionalActualizado) for e in self._eventos):
            self._eventos.append(PlanNutricionalActualizado(plan_id=self._id))

    def _verificar_modificable(self) -> None:
        if self._estado != EstadoPlan.ACTIVO:
            raise PlanNoModificableError(self._estado)

    def _obtener_dia(self, numero_dia: int) -> PlanDia:
        # I-P: fuera de 1..N el día no puede existir (regla de negocio, no recurso ausente).
        if numero_dia < 1 or numero_dia > self._duracion.dias:
            raise DiaFueraDeDuracionError(numero_dia, self._duracion.dias)
        for d in self._dias:
            if d.numero_dia == numero_dia:
                return d
        # Solo en un plan guardado antes de I-P al que le falte ese día.
        raise DiaNoEncontradoError(numero_dia)
