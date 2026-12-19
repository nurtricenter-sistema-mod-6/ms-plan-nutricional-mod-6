"""Pruebas unitarias del Aggregate Root `PlanNutricional`.

Es el corazón del Bounded Context: protege todas las invariantes del plan
(duración, días 1..N según la duración, ciclo de vida). No tiene ninguna dependencia de
infraestructura, por lo que se prueba con objetos reales y sin mocks.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from plan_nutricional.domain.exceptions.plan_exceptions import (
    DiaFueraDeDuracionError,
    DiaNoEncontradoError,
    PlanNoModificableError,
    RecetaDuplicadaError,
    TiempoComidaDuplicadoError,
    TiempoComidaNoEncontradoError,
    TransicionEstadoInvalidaError,
)
from plan_nutricional.domain.model.enums import EstadoPlan, TipoTiempoComida
from plan_nutricional.domain.model.plan_nutricional import PlanNutricional
from plan_nutricional.domain.model.plan_dia import PlanDia
from plan_nutricional.domain.model.value_objects import (
    DuracionPlan,
    NecesidadNutricional,
    RecomendacionNutricional,
)


# ---------------------------------------------------------------------------
# Creación
# ---------------------------------------------------------------------------


class TestCrearPlan:
    @pytest.mark.parametrize(
        "dias_duracion, fecha_fin_esperada",
        [
            (15, date(2026, 1, 15)),
            (30, date(2026, 1, 30)),
        ],
    )
    def test_crear_calcula_la_fecha_fin_segun_la_duracion(
        self, necesidad, dias_duracion, fecha_fin_esperada
    ):
        # Arrange / Act
        plan = PlanNutricional.crear(
            paciente_id=uuid4(),
            fecha_inicio=date(2026, 1, 1),
            duracion=DuracionPlan(dias=dias_duracion),
            necesidad=necesidad,
            recomendacion=RecomendacionNutricional(texto="Dieta hipocalórica"),
        )

        # Assert — la fecha de inicio cuenta como día 1, de ahí el "- 1"
        assert plan.fecha_fin == fecha_fin_esperada

    def test_crear_deja_el_plan_activo(self, construir_plan):
        # Arrange / Act
        plan = construir_plan()

        # Assert
        assert plan.estado is EstadoPlan.ACTIVO
        assert plan.es_activo is True

    @pytest.mark.parametrize("dias_duracion", [15, 30])
    def test_crear_genera_exactamente_los_dias_uno_a_n_vacios(
        self, construir_plan, dias_duracion
    ):
        # Arrange / Act — invariante I-P: el plan nace con sus N días
        plan = construir_plan(dias_duracion=dias_duracion)

        # Assert
        assert [d.numero_dia for d in plan.dias] == list(range(1, dias_duracion + 1))
        assert all(d.plan_id == plan.id for d in plan.dias)
        assert all(d.tiempos_comida == [] for d in plan.dias)

    def test_crear_asigna_un_identificador_distinto_a_cada_plan(self, construir_plan):
        # Arrange / Act
        primero = construir_plan()
        segundo = construir_plan()

        # Assert
        assert primero.id != segundo.id


# ---------------------------------------------------------------------------
# Gestión de días
# ---------------------------------------------------------------------------


class TestDiasDelPlan:
    def test_el_plan_no_expone_una_operacion_para_agregar_dias(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act / Assert — los días 1..N los fija la duración; no se agregan a mano
        assert not hasattr(plan, "agregar_dia")

    @pytest.mark.parametrize(
        "dias_duracion, numero_dia",
        [
            (15, 0),
            (15, 16),
            (15, -1),
            (30, 31),
            (30, 0),
        ],
    )
    def test_operar_sobre_un_dia_fuera_de_duracion_lanza_error(
        self, construir_plan, dias_duracion, numero_dia
    ):
        # Arrange
        plan = construir_plan(dias_duracion=dias_duracion)

        # Act / Assert — solo existen los días entre 1 y la duración del plan
        with pytest.raises(DiaFueraDeDuracionError):
            plan.agregar_tiempo_comida(numero_dia, TipoTiempoComida.DESAYUNO)

        assert len(plan.dias) == dias_duracion

    def test_un_dia_que_falta_en_un_plan_rehidratado_lanza_dia_no_encontrado(
        self, necesidad
    ):
        # Arrange — un plan antiguo (anterior a I-P) guardado sin el día 2
        plan_id = uuid4()
        plan = PlanNutricional(
            id=plan_id,
            paciente_id=uuid4(),
            fecha_inicio=date(2026, 1, 1),
            fecha_fin=date(2026, 1, 15),
            estado=EstadoPlan.ACTIVO,
            duracion=DuracionPlan(dias=15),
            necesidad=necesidad,
            recomendacion=RecomendacionNutricional(texto="Mantener"),
            dias=[PlanDia.crear(plan_id=plan_id, numero_dia=1)],
        )

        # Act / Assert
        with pytest.raises(DiaNoEncontradoError):
            plan.agregar_tiempo_comida(2, TipoTiempoComida.DESAYUNO)


class TestVaciarDia:
    def test_vaciar_dia_quita_sus_tiempos_de_comida_y_conserva_el_dia(
        self, construir_plan
    ):
        # Arrange
        plan = construir_plan()
        plan.agregar_tiempo_comida(1, TipoTiempoComida.DESAYUNO)
        plan.agregar_tiempo_comida(1, TipoTiempoComida.CENA)
        plan.agregar_tiempo_comida(2, TipoTiempoComida.ALMUERZO)

        # Act
        plan.vaciar_dia(1)

        # Assert
        assert [d.numero_dia for d in plan.dias] == list(range(1, 16))
        assert plan.dias[0].tiempos_comida == []
        assert [t.tipo for t in plan.dias[1].tiempos_comida] == [
            TipoTiempoComida.ALMUERZO
        ]

    def test_vaciar_dia_fuera_de_duracion_lanza_error(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act / Assert
        with pytest.raises(DiaFueraDeDuracionError):
            plan.vaciar_dia(16)

    def test_vaciar_dia_en_plan_no_activo_lanza_error(self, construir_plan):
        # Arrange
        plan = construir_plan(estado=EstadoPlan.CANCELADO)

        # Act / Assert
        with pytest.raises(PlanNoModificableError):
            plan.vaciar_dia(1)


class TestCopiaDefensiva:
    """`plan.dias` devuelve `list(self._dias)`: una copia, no la lista interna.

    Es lo que impide que un consumidor del agregado modifique su estado saltándose
    las invariantes.
    """

    def test_modificar_la_lista_devuelta_no_altera_el_plan(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act — se intenta mutar el agregado por la puerta de atrás
        dias_expuestos = plan.dias
        dias_expuestos.clear()

        # Assert — el agregado conserva su estado
        assert len(plan.dias) == 15

    def test_cada_lectura_devuelve_una_lista_distinta(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act / Assert
        assert plan.dias is not plan.dias


# ---------------------------------------------------------------------------
# Tiempos de comida y recetas (delegación en las entidades hijas)
# ---------------------------------------------------------------------------


class TestTiemposDeComida:
    def test_agregar_tiempo_comida_lo_asocia_al_dia_indicado(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act
        tiempo = plan.agregar_tiempo_comida(1, TipoTiempoComida.DESAYUNO)

        # Assert
        assert tiempo.tipo is TipoTiempoComida.DESAYUNO
        assert plan.dias[0].tiempos_comida == [tiempo]

    def test_agregar_tiempo_comida_repetido_en_el_mismo_dia_lanza_error(
        self, construir_plan
    ):
        # Arrange
        plan = construir_plan()
        plan.agregar_tiempo_comida(1, TipoTiempoComida.CENA)

        # Act / Assert — un día no puede tener dos cenas
        with pytest.raises(TiempoComidaDuplicadoError):
            plan.agregar_tiempo_comida(1, TipoTiempoComida.CENA)

    def test_eliminar_tiempo_comida_inexistente_lanza_error(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act / Assert
        with pytest.raises(TiempoComidaNoEncontradoError):
            plan.eliminar_tiempo_comida(1, TipoTiempoComida.MERIENDA)


class TestRecetas:
    @pytest.fixture
    def plan_con_desayuno(self, construir_plan):
        plan = construir_plan()
        plan.agregar_tiempo_comida(1, TipoTiempoComida.DESAYUNO)
        return plan

    def test_agregar_receta_la_asocia_con_su_porcion(self, plan_con_desayuno):
        # Act
        receta = plan_con_desayuno.agregar_receta(
            numero_dia=1,
            tipo=TipoTiempoComida.DESAYUNO,
            nombre="Avena",
            descripcion="Con fruta",
            instrucciones="Mezclar y servir",
            cantidad=Decimal("250"),
            unidad="g",
        )

        # Assert
        assert receta.nombre == "Avena"
        assert receta.porcion.cantidad == Decimal("250")
        assert receta.porcion.unidad == "g"

    def test_agregar_receta_con_nombre_repetido_lanza_error_ignorando_mayusculas(
        self, plan_con_desayuno
    ):
        # Arrange
        plan_con_desayuno.agregar_receta(
            1, TipoTiempoComida.DESAYUNO, "Avena", "d", "i", Decimal("100"), "g"
        )

        # Act / Assert — la comparación de nombres es case-insensitive
        with pytest.raises(RecetaDuplicadaError):
            plan_con_desayuno.agregar_receta(
                1, TipoTiempoComida.DESAYUNO, "AVENA", "d", "i", Decimal("100"), "g"
            )

    def test_agregar_receta_con_cantidad_no_positiva_propaga_value_error(
        self, plan_con_desayuno
    ):
        # Act / Assert — la validación vive en el Value Object Porcion
        with pytest.raises(ValueError, match="mayor que cero"):
            plan_con_desayuno.agregar_receta(
                1, TipoTiempoComida.DESAYUNO, "Avena", "d", "i", Decimal("0"), "g"
            )

    def test_agregar_receta_en_tiempo_de_comida_inexistente_lanza_error(
        self, construir_plan
    ):
        # Arrange — el día existe pero no tiene el tiempo de comida pedido
        plan = construir_plan()

        # Act / Assert
        with pytest.raises(TiempoComidaNoEncontradoError):
            plan.agregar_receta(
                1, TipoTiempoComida.CENA, "Sopa", "d", "i", Decimal("300"), "ml"
            )

    def test_eliminar_receta_la_quita_del_tiempo_de_comida(self, plan_con_desayuno):
        # Arrange
        receta = plan_con_desayuno.agregar_receta(
            1, TipoTiempoComida.DESAYUNO, "Avena", "d", "i", Decimal("250"), "g"
        )

        # Act
        plan_con_desayuno.eliminar_receta(1, TipoTiempoComida.DESAYUNO, receta.id)

        # Assert
        tiempo = plan_con_desayuno.dias[0].tiempos_comida[0]
        assert tiempo.recetas == []


# ---------------------------------------------------------------------------
# Recomendación
# ---------------------------------------------------------------------------


class TestModificarRecomendacion:
    def test_modificar_recomendacion_reemplaza_el_value_object(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act
        plan.modificar_recomendacion("Aumentar consumo de fibra")

        # Assert
        assert plan.recomendacion == RecomendacionNutricional(
            texto="Aumentar consumo de fibra"
        )

    def test_modificar_recomendacion_con_texto_vacio_lanza_value_error(
        self, construir_plan
    ):
        # Arrange
        plan = construir_plan()

        # Act / Assert
        with pytest.raises(ValueError, match="no puede estar vacía"):
            plan.modificar_recomendacion("   ")

    def test_modificar_recomendacion_en_plan_no_activo_lanza_error(
        self, construir_plan
    ):
        # Arrange
        plan = construir_plan(estado=EstadoPlan.FINALIZADO)

        # Act / Assert
        with pytest.raises(PlanNoModificableError):
            plan.modificar_recomendacion("Otro texto")


# ---------------------------------------------------------------------------
# Ciclo de vida: matriz completa de transiciones de estado
# ---------------------------------------------------------------------------

HOY = date(2026, 3, 10)


class TestTransicionesDeEstado:
    """Transiciones permitidas:

    ACTIVO     → FINALIZADO, CANCELADO
    FINALIZADO → (ninguna)
    CANCELADO  → (ninguna)
    """

    @pytest.mark.parametrize(
        "estado_destino", [EstadoPlan.FINALIZADO, EstadoPlan.CANCELADO]
    )
    def test_desde_activo_se_puede_finalizar_o_cancelar(
        self, construir_plan, estado_destino
    ):
        # Arrange
        plan = construir_plan()

        # Act
        plan.cambiar_estado(estado_destino, HOY)

        # Assert
        assert plan.estado is estado_destino
        assert plan.es_activo is False

    @pytest.mark.parametrize(
        "estado_inicial, estado_destino",
        [
            (EstadoPlan.ACTIVO, EstadoPlan.ACTIVO),
            (EstadoPlan.FINALIZADO, EstadoPlan.ACTIVO),
            (EstadoPlan.FINALIZADO, EstadoPlan.CANCELADO),
            (EstadoPlan.FINALIZADO, EstadoPlan.FINALIZADO),
            (EstadoPlan.CANCELADO, EstadoPlan.ACTIVO),
            (EstadoPlan.CANCELADO, EstadoPlan.FINALIZADO),
            (EstadoPlan.CANCELADO, EstadoPlan.CANCELADO),
        ],
    )
    def test_transicion_no_permitida_lanza_error_y_conserva_el_estado(
        self, construir_plan, estado_inicial, estado_destino
    ):
        # Arrange
        plan = construir_plan(estado=estado_inicial)

        # Act / Assert
        with pytest.raises(TransicionEstadoInvalidaError):
            plan.cambiar_estado(estado_destino, HOY)

        assert plan.estado is estado_inicial

    def test_finalizar_es_un_atajo_de_cambiar_estado(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act
        plan.finalizar(HOY)

        # Assert
        assert plan.estado is EstadoPlan.FINALIZADO

    def test_cancelar_es_un_atajo_de_cambiar_estado(self, construir_plan):
        # Arrange
        plan = construir_plan()

        # Act
        plan.cancelar(HOY)

        # Assert
        assert plan.estado is EstadoPlan.CANCELADO


# ---------------------------------------------------------------------------
# Rehidratación desde el repositorio
# ---------------------------------------------------------------------------


def test_constructor_rehidrata_un_plan_con_todos_sus_datos():
    """El constructor (a diferencia de `crear`) reconstruye un plan ya existente
    tal como lo devuelve el repositorio, sin recalcular nada."""
    # Arrange
    plan_id, paciente_id = uuid4(), uuid4()

    # Act
    plan = PlanNutricional(
        id=plan_id,
        paciente_id=paciente_id,
        fecha_inicio=date(2026, 1, 1),
        fecha_fin=date(2026, 1, 15),
        estado=EstadoPlan.FINALIZADO,
        duracion=DuracionPlan(dias=15),
        necesidad=NecesidadNutricional(
            calorias=Decimal("1800"),
            proteinas=Decimal("100"),
            grasas=Decimal("50"),
            carbohidratos=Decimal("200"),
        ),
        recomendacion=RecomendacionNutricional(texto="Mantener"),
        dias=[],
    )

    # Assert
    assert plan.id == plan_id
    assert plan.paciente_id == paciente_id
    assert plan.estado is EstadoPlan.FINALIZADO
    assert plan.duracion.dias == 15


def test_un_plan_recien_creado_expone_todos_sus_datos_de_cabecera(necesidad):
    """Las propiedades de solo lectura son el contrato que consume el mapper.

    Se comprueban juntas porque forman una sola unidad de comportamiento: lo que
    el agregado publica hacia fuera tras la creación.
    """
    # Arrange
    paciente_id = uuid4()
    fecha_inicio = date(2026, 1, 1)

    # Act
    plan = PlanNutricional.crear(
        paciente_id=paciente_id,
        fecha_inicio=fecha_inicio,
        duracion=DuracionPlan(dias=15),
        necesidad=necesidad,
        recomendacion=RecomendacionNutricional(texto="Dieta hipocalórica"),
    )

    # Assert
    assert plan.paciente_id == paciente_id
    assert plan.fecha_inicio == fecha_inicio
    assert plan.fecha_fin == date(2026, 1, 15)
    assert plan.estado is EstadoPlan.ACTIVO
    assert plan.duracion.dias == 15
    assert plan.necesidad is necesidad
    assert plan.recomendacion.texto == "Dieta hipocalórica"
    assert plan.es_activo is True
    assert len(plan.dias) == 15


# ---------------------------------------------------------------------------
# Datos de entrada fuera del dominio (I-P1, I-P2)
# ---------------------------------------------------------------------------


def _crear(paciente_id, fecha_inicio, dias=15):
    return PlanNutricional.crear(
        paciente_id=paciente_id,
        fecha_inicio=fecha_inicio,
        duracion=DuracionPlan(dias=dias),
        necesidad=NecesidadNutricional(
            calorias=Decimal("2000"),
            proteinas=Decimal("100"),
            grasas=Decimal("70"),
            carbohidratos=Decimal("250"),
        ),
        recomendacion=RecomendacionNutricional(texto="Hidratarse"),
    )


class TestCrearPlanConDatosFueraDelDominio:
    @pytest.mark.parametrize(
        "fecha_inicio", [date(9999, 12, 31), date(2100, 1, 1), date(1999, 12, 31)]
    )
    def test_una_fecha_de_inicio_fuera_del_rango_se_rechaza_con_su_codigo(
        self, fecha_inicio
    ):
        # Arrange
        from plan_nutricional.domain.exceptions.plan_exceptions import (
            FechaInicioFueraDeRangoError,
        )

        # Act / Assert
        with pytest.raises(FechaInicioFueraDeRangoError) as error:
            _crear(uuid4(), fecha_inicio)
        assert error.value.codigo == "FECHA_INICIO_FUERA_DE_RANGO"

    def test_la_ultima_fecha_de_inicio_admitida_crea_el_plan(self):
        # Act
        plan = _crear(uuid4(), date(2099, 12, 17), dias=15)

        # Assert
        assert plan.fecha_fin == date(2099, 12, 31)

    def test_un_paciente_id_vacio_se_rechaza_sin_inventar_el_dato(self):
        # Arrange
        from uuid import UUID

        from plan_nutricional.domain.exceptions.plan_exceptions import IdInvalidoError

        # Act / Assert — D6 y D2.1: un UUID nulo es un id inválido, con el campo en camelCase
        with pytest.raises(IdInvalidoError) as error:
            _crear(UUID(int=0), date(2026, 1, 1))
        assert error.value.codigo == "ID_INVALIDO"
        assert (
            str(error.value)
            == "El identificador 'pacienteId' no tiene un formato válido."
        )
