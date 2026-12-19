"""Pruebas de la traducción de errores de dominio a respuestas HTTP (D2).

`register_exception_handlers(app)` instala el pipeline de errores: cada excepción
del dominio se convierte en un `JSONResponse` con el cuerpo común del sistema
`{"codigo": "...", "mensaje": "..."}` (D2). Una regla de negocio o una
entrada inválida es 400 (nunca 422), un recurso inexistente también 400 (D2) y un
conflicto 409.

**Por qué es una prueba unitaria y no de integración.** Los manejadores no usan el
`request` para un error de dominio; Starlette los deja accesibles en
`app.exception_handlers`. Se invocan directamente sobre un `FastAPI()` desnudo: sin
rutas, sin cliente HTTP y sin base de datos. Lo que se prueba aquí es **la tabla
de traducción**. Que FastAPI enrute de verdad una excepción hasta su manejador lo
cubren `tests/integration/test_planes_api_flujo_incorrecto.py` y
`tests/integration/test_errores_y_seguridad.py`.
"""

import json
from datetime import date
from uuid import UUID, uuid4

import asyncpg
import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import (
    DataError,
    DBAPIError,
    IntegrityError,
    InterfaceError,
    OperationalError,
)
from sqlalchemy.exc import TimeoutError as TimeoutDelPool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request

from plan_nutricional.domain import exceptions as excepciones_de_dominio
from plan_nutricional.domain.exceptions import (
    DiaFueraDeDuracionError,
    DiaNoEncontradoError,
    FechaInicioFueraDeRangoError,
    IdInvalidoError,
    PlanNoEncontradoError,
    PlanNoModificableError,
    AsesoramientoNoHabilitadoError,
    PlanNutricionalDomainError,
    PlantillaDiaDuplicadoError,
    PlantillaDiaFueraDeDuracionError,
    PlantillaDiaNoEncontradoError,
    PlantillaDuplicadaError,
    PlantillaNoEncontradaError,
    PlantillaRecetaNoEncontradaError,
    PlantillaTiempoComidaDuplicadoError,
    PlantillaTiempoComidaNoEncontradoError,
    RecetaCatalogoDuplicadaError,
    RecetaCatalogoInactivaError,
    RecetaCatalogoNoEncontradaError,
    RecetaDuplicadaError,
    RecetaNoEncontradaError,
    TiempoComidaDuplicadoError,
    TiempoComidaNoEncontradoError,
    TransicionEstadoInvalidaError,
)
from plan_nutricional.domain.model import EstadoPlan, TipoTiempoComida
from plan_nutricional.presentation.api.exception_handlers import (
    MENSAJE_CONFLICTO_DE_DATOS,
    MENSAJE_ERROR_INTERNO,
    ErrorHttp,
    register_exception_handlers,
)
from plan_nutricional.presentation.api.main import app

# Tabla de traducción: (excepción ya construida, status HTTP, `codigo`).
# Es el contrato público del microservicio frente a sus clientes.
CASOS = [
    # 400 — el recurso no existe (D2: el 404 queda solo para un path que no existe)
    (PlanNoEncontradoError(uuid4()), 400, "PLAN_NO_ENCONTRADO"),
    (DiaNoEncontradoError(3), 400, "DIA_NO_ENCONTRADO"),
    (
        TiempoComidaNoEncontradoError(TipoTiempoComida.DESAYUNO),
        400,
        "TIEMPO_COMIDA_NO_ENCONTRADO",
    ),
    (RecetaNoEncontradaError(uuid4()), 400, "RECETA_NO_ENCONTRADA"),
    (
        RecetaCatalogoNoEncontradaError(uuid4()),
        400,
        "RECETA_CATALOGO_NO_ENCONTRADA",
    ),
    (PlantillaNoEncontradaError(uuid4()), 400, "PLANTILLA_NO_ENCONTRADA"),
    (PlantillaDiaNoEncontradoError(2), 400, "PLANTILLA_DIA_NO_ENCONTRADO"),
    (
        PlantillaTiempoComidaNoEncontradoError(TipoTiempoComida.CENA),
        400,
        "PLANTILLA_TIEMPO_COMIDA_NO_ENCONTRADO",
    ),
    (
        PlantillaRecetaNoEncontradaError(uuid4()),
        400,
        "PLANTILLA_RECETA_NO_ENCONTRADA",
    ),
    # 409 — conflicto con el estado actual del recurso o con los datos existentes
    (PlanNoModificableError(EstadoPlan.FINALIZADO), 409, "PLAN_NO_MODIFICABLE"),
    (AsesoramientoNoHabilitadoError(UUID(int=1)), 400, "ASESORAMIENTO_NO_HABILITADO"),
    (
        TransicionEstadoInvalidaError(EstadoPlan.FINALIZADO, EstadoPlan.ACTIVO),
        409,
        "TRANSICION_ESTADO_INVALIDA",
    ),
    (
        TiempoComidaDuplicadoError(TipoTiempoComida.DESAYUNO),
        409,
        "TIEMPO_COMIDA_DUPLICADO",
    ),
    (RecetaDuplicadaError("Avena con frutas"), 409, "RECETA_DUPLICADA"),
    (RecetaCatalogoInactivaError(uuid4()), 409, "RECETA_CATALOGO_INACTIVA"),
    (
        RecetaCatalogoDuplicadaError("Avena con frutas"),
        409,
        "RECETA_CATALOGO_DUPLICADA",
    ),
    (PlantillaDuplicadaError("Hipocalórica"), 409, "PLANTILLA_DUPLICADA"),
    (PlantillaDiaDuplicadoError(1), 409, "PLANTILLA_DIA_DUPLICADO"),
    (
        PlantillaTiempoComidaDuplicadoError(TipoTiempoComida.ALMUERZO),
        409,
        "PLANTILLA_TIEMPO_COMIDA_DUPLICADO",
    ),
    # 400 — la petición viola una regla de negocio (D2: nunca 422)
    (DiaFueraDeDuracionError(99, 15), 400, "DIA_FUERA_DE_DURACION"),
    (
        FechaInicioFueraDeRangoError(
            date(9999, 12, 31), date(2000, 1, 1), date(2099, 12, 31)
        ),
        400,
        "FECHA_INICIO_FUERA_DE_RANGO",
    ),
    (IdInvalidoError("paciente_id"), 400, "ID_INVALIDO"),
    (
        PlantillaDiaFueraDeDuracionError(99, 15),
        400,
        "PLANTILLA_DIA_FUERA_DE_DURACION",
    ),
    (ValueError("La duración del plan debe ser 15 o 30 días."), 400, "VALOR_INVALIDO"),
]


@pytest.fixture
def app_con_manejadores() -> FastAPI:
    """App de FastAPI sin rutas, solo con los manejadores registrados."""
    app = FastAPI()
    register_exception_handlers(app)
    return app


@pytest.mark.parametrize(
    ("excepcion", "status_esperado", "codigo_esperado"),
    CASOS,
    ids=[codigo for _, _, codigo in CASOS],
)
async def test_cada_excepcion_de_dominio_se_traduce_al_status_y_codigo_esperados(
    app_con_manejadores, excepcion, status_esperado, codigo_esperado
):
    # Arrange
    manejador = app_con_manejadores.exception_handlers[type(excepcion)]

    # Act — los manejadores de dominio no usan el `request`, por eso se pasa None
    respuesta = await manejador(_request(), excepcion)

    # Assert — cuerpo común del sistema, sin campos extra; el texto de un ValueError no
    # viaja al cliente (D2.1)
    cuerpo = json.loads(respuesta.body)
    mensaje_esperado = (
        "Un valor de la solicitud no es válido."
        if type(excepcion) is ValueError
        else str(excepcion)
    )
    assert respuesta.status_code == status_esperado
    assert cuerpo == {"codigo": codigo_esperado, "mensaje": mensaje_esperado}


def test_ninguna_excepcion_de_dominio_se_traduce_a_422():
    # Act / Assert — D2: las reglas de negocio son 400, nunca 422
    assert all(status != 422 for _, status, _ in CASOS)


async def test_el_mensaje_de_la_respuesta_reproduce_el_mensaje_del_dominio(
    app_con_manejadores,
):
    # Arrange — el mensaje lo escribe el dominio; la capa HTTP no lo reescribe
    plan_id = uuid4()
    excepcion = PlanNoEncontradoError(plan_id)
    manejador = app_con_manejadores.exception_handlers[PlanNoEncontradoError]

    # Act
    respuesta = await manejador(_request(), excepcion)

    # Assert
    cuerpo = json.loads(respuesta.body)
    assert str(plan_id) in cuerpo["mensaje"]


def test_toda_excepcion_de_dominio_declarada_tiene_un_manejador_registrado(
    app_con_manejadores,
):
    """Red de seguridad: una excepción nueva sin manejador acabaría en un 500.

    Recorre las excepciones que exporta `domain.exceptions` y exige que cada una
    esté registrada. Si mañana se añade una y se olvida el manejador, este test
    lo dice antes de que un cliente reciba un error opaco.
    """
    # Arrange
    declaradas = {
        getattr(excepciones_de_dominio, nombre)
        for nombre in excepciones_de_dominio.__all__
    } - {PlanNutricionalDomainError}

    # Act
    registradas = set(app_con_manejadores.exception_handlers)

    # Assert
    assert declaradas <= registradas, (
        f"Sin manejador HTTP: {sorted(e.__name__ for e in declaradas - registradas)}"
    )


def test_los_casos_probados_cubren_todas_las_excepciones_de_dominio(
    app_con_manejadores,
):
    """Evita que la tabla `CASOS` se quede atrás respecto a las excepciones declaradas."""
    # Arrange
    probadas = {type(excepcion) for excepcion, _, _ in CASOS}
    declaradas = {
        getattr(excepciones_de_dominio, nombre)
        for nombre in excepciones_de_dominio.__all__
    } - {PlanNutricionalDomainError}

    # Act / Assert
    assert declaradas | {ValueError} == probadas


# ---------------------------------------------------------------------------
# Pipeline completo sobre la app real (mismas pruebas que ms-catering)
# ---------------------------------------------------------------------------


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/planes", "headers": []})


def _manejador_para(excepcion: BaseException):
    """Primer manejador registrado en la MRO de la excepción, como lo busca Starlette."""
    for clase in type(excepcion).__mro__:
        if clase in app.exception_handlers:
            return app.exception_handlers[clase]
    raise AssertionError(f"Sin manejador para {type(excepcion).__name__}")


async def _responder(excepcion: BaseException) -> tuple[int, dict, dict]:
    respuesta = await _manejador_para(excepcion)(_request(), excepcion)
    return respuesta.status_code, json.loads(respuesta.body), dict(respuesta.headers)


async def test_un_error_de_dominio_sin_entrada_en_la_tabla_responde_400():
    # Arrange
    class ReglaNueva(PlanNutricionalDomainError):
        codigo = "REGLA_NUEVA"

    # Act
    status, cuerpo, _ = await _responder(ReglaNueva("Regla incumplida"))

    # Assert
    assert status == 400
    assert cuerpo == {"codigo": "REGLA_NUEVA", "mensaje": "Regla incumplida"}


async def test_un_validation_error_de_pydantic_no_es_culpa_del_cliente_y_responde_500():
    """Un modelo de respuesta mal construido es un bug del servidor, no un 400."""
    # Arrange
    from pydantic import BaseModel, ValidationError

    class _Modelo(BaseModel):
        cantidad: int

    try:
        _Modelo(cantidad="mucho")
    except ValidationError as error:
        excepcion = error

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 500
    assert cuerpo == {"codigo": "ERROR_INTERNO", "mensaje": MENSAJE_ERROR_INTERNO}


# ---------------------------------------------------------------------------
# Errores de la petición
# ---------------------------------------------------------------------------


async def test_la_validacion_de_la_peticion_responde_400_y_nunca_422():
    # Arrange
    excepcion = RequestValidationError(
        [{"loc": ("body", "paciente_id"), "msg": "Field required", "type": "missing"}]
    )

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert — D2.1: el campo en camelCase y sin el texto de Pydantic
    assert status == 400
    assert cuerpo == {
        "codigo": "SOLICITUD_INVALIDA",
        "mensaje": "El campo 'pacienteId' no tiene un valor válido.",
    }


async def test_la_validacion_sin_campo_usa_el_mensaje_general_de_solicitud_invalida():
    # Arrange — p. ej. un cuerpo que no es JSON
    excepcion = RequestValidationError(
        [{"loc": ("body", 1), "msg": "JSON decode error", "type": "json_invalid"}]
    )

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 400
    assert cuerpo == {
        "codigo": "SOLICITUD_INVALIDA",
        "mensaje": "La solicitud no es válida.",
    }


@pytest.mark.parametrize("origen", ["path", "query"])
async def test_un_id_mal_formado_en_la_ruta_o_la_query_responde_400_id_invalido(origen):
    # Arrange
    excepcion = RequestValidationError(
        [
            {
                "loc": (origen, "plan_id"),
                "msg": "Input should be a valid UUID",
                "type": "uuid_parsing",
            }
        ]
    )

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 400
    assert cuerpo == {
        "codigo": "ID_INVALIDO",
        "mensaje": "El identificador 'planId' no tiene un formato válido.",
    }


async def test_un_value_error_de_un_value_object_responde_400_valor_invalido_sin_su_texto():
    # Act
    status, cuerpo, _ = await _responder(
        ValueError("La recomendación nutricional no puede estar vacía.")
    )

    # Assert
    assert status == 400
    assert cuerpo == {
        "codigo": "VALOR_INVALIDO",
        "mensaje": "Un valor de la solicitud no es válido.",
    }


@pytest.mark.parametrize(
    "excepcion",
    [
        RequestValidationError(
            [
                {
                    "loc": ("body", "paciente_id"),
                    "msg": "Field required",
                    "type": "missing",
                }
            ]
        ),
        ValueError("La dirección no puede estar vacía."),
    ],
    ids=["validacion", "valor_invalido"],
)
async def test_un_error_de_la_solicitud_deja_su_detalle_en_el_log_y_no_en_la_respuesta(
    excepcion, caplog
):
    # Arrange
    caplog.set_level("INFO")

    # Act
    await _responder(excepcion)

    # Assert — D2.1: el detalle no viaja al cliente, pero queda para diagnosticar
    registros = [r for r in caplog.records if r.name.endswith("exception_handlers")]
    assert len(registros) == 1
    assert registros[0].levelname == "INFO"
    assert "/planes" in registros[0].getMessage()


@pytest.mark.parametrize(
    ("status", "codigo"),
    [
        (404, "RECURSO_NO_ENCONTRADO"),
        (405, "METODO_NO_PERMITIDO"),
        (401, "NO_AUTENTICADO"),
        (403, "ACCESO_DENEGADO"),
        (413, "SOLICITUD_DEMASIADO_GRANDE"),
        (415, "TIPO_DE_CONTENIDO_NO_SOPORTADO"),
    ],
)
async def test_un_http_exception_sin_codigo_usa_el_codigo_de_su_status(status, codigo):
    # Arrange — así llegan la ruta inexistente (404) y el método no permitido (405)
    excepcion = StarletteHTTPException(status_code=status, detail="Not Found")

    # Act
    status_obtenido, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status_obtenido == status
    assert cuerpo["codigo"] == codigo
    assert cuerpo["mensaje"] != "Not Found"


async def test_un_error_http_con_codigo_conserva_codigo_mensaje_y_cabeceras():
    # Arrange
    excepcion = ErrorHttp(
        401, "NO_AUTENTICADO", "Token inválido", {"WWW-Authenticate": "Bearer"}
    )

    # Act
    status, cuerpo, cabeceras = await _responder(excepcion)

    # Assert
    assert status == 401
    assert cuerpo == {"codigo": "NO_AUTENTICADO", "mensaje": "Token inválido"}
    assert cabeceras["www-authenticate"] == "Bearer"


# ---------------------------------------------------------------------------
# Base de datos: conflicto (409) o no disponible (503)
# ---------------------------------------------------------------------------


async def test_una_violacion_de_integridad_responde_409_conflicto_de_datos():
    # Arrange
    excepcion = IntegrityError("INSERT ...", {}, Exception("duplicate key value"))

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 409
    assert cuerpo["codigo"] == "CONFLICTO_DE_DATOS"
    assert "duplicate key" not in cuerpo["mensaje"]


async def test_un_dato_que_la_base_rechaza_responde_400_dato_fuera_de_rango():
    # Arrange — p. ej. un texto más largo que la columna o con un carácter NUL
    excepcion = DataError(
        "INSERT ...", {}, Exception("value too long for type character varying(200)")
    )

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 400
    assert cuerpo == {
        "codigo": "DATO_FUERA_DE_RANGO",
        "mensaje": "Un valor de la solicitud excede la longitud o el rango permitido.",
    }


@pytest.mark.parametrize(
    ("excepcion", "status_esperado", "cuerpo_esperado"),
    [
        (
            RuntimeError("bug"),
            500,
            {
                "codigo": "ERROR_INTERNO",
                "mensaje": "Ocurrió un error interno. Intente nuevamente o contacte al administrador.",
            },
        ),
        (
            OSError("red inalcanzable"),
            503,
            {
                "codigo": "SERVICIO_NO_DISPONIBLE",
                "mensaje": "El servicio no está disponible en este momento. Intente nuevamente en unos segundos.",
            },
        ),
        (
            IntegrityError("INSERT ...", {}, Exception("duplicate key value")),
            409,
            {
                "codigo": "CONFLICTO_DE_DATOS",
                "mensaje": "La operación entra en conflicto con datos existentes.",
            },
        ),
        (
            StarletteHTTPException(status_code=401),
            401,
            {
                "codigo": "NO_AUTENTICADO",
                "mensaje": "Se requiere un token válido emitido por el API Gateway.",
            },
        ),
        (
            StarletteHTTPException(status_code=413),
            413,
            {
                "codigo": "SOLICITUD_DEMASIADO_GRANDE",
                "mensaje": "La solicitud supera el tamaño máximo permitido.",
            },
        ),
        (
            StarletteHTTPException(status_code=415),
            415,
            {
                "codigo": "TIPO_DE_CONTENIDO_NO_SOPORTADO",
                "mensaje": "El tipo de contenido de la solicitud no está soportado.",
            },
        ),
    ],
    ids=["500", "503", "409", "401", "413", "415"],
)
async def test_los_errores_genericos_usan_el_codigo_y_mensaje_del_catalogo_comun(
    excepcion, status_esperado, cuerpo_esperado
):
    # Act — D2.1: idénticos en todos los servicios
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == status_esperado
    assert cuerpo == cuerpo_esperado


@pytest.mark.parametrize(
    "excepcion",
    [
        OperationalError("SELECT 1", {}, Exception("connection refused")),
        InterfaceError("SELECT 1", {}, Exception("connection is closed")),
        DBAPIError(
            "SELECT 1", {}, Exception("connection lost"), connection_invalidated=True
        ),
        TimeoutDelPool("QueuePool limit reached"),
        ConnectionRefusedError(10061, "conexión rechazada"),
        OSError("red inalcanzable"),
        TimeoutError("tiempo agotado"),
        asyncpg.exceptions.ConnectionDoesNotExistError("connection was closed"),
        asyncpg.exceptions.CannotConnectNowError("the database system is starting up"),
    ],
    ids=lambda e: type(e).__name__,
)
async def test_una_base_inalcanzable_responde_503_servicio_no_disponible(excepcion):
    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 503
    assert cuerpo["codigo"] == "SERVICIO_NO_DISPONIBLE"
    assert str(excepcion) not in cuerpo["mensaje"]


class _ErrorDelDriver(Exception):
    """Error del driver tal como lo adapta SQLAlchemy para asyncpg: trae `sqlstate`."""

    def __init__(self, sqlstate: str) -> None:
        super().__init__(f"sqlstate {sqlstate}")
        self.sqlstate = sqlstate


@pytest.mark.parametrize(
    ("sqlstate", "status_esperado", "codigo_esperado"),
    [
        ("22001", 400, "DATO_FUERA_DE_RANGO"),  # valor demasiado largo para la columna
        ("22P05", 400, "DATO_FUERA_DE_RANGO"),  # carácter no traducible (NUL)
        ("23505", 409, "CONFLICTO_DE_DATOS"),  # clave única duplicada
        ("08006", 503, "SERVICIO_NO_DISPONIBLE"),  # conexión perdida
        ("57P01", 503, "SERVICIO_NO_DISPONIBLE"),  # el servidor se está apagando
    ],
)
async def test_un_dbapi_error_generico_se_clasifica_por_su_sqlstate(
    sqlstate, status_esperado, codigo_esperado
):
    # Arrange — el adaptador de asyncpg no siempre usa la subclase (DataError, IntegrityError…)
    excepcion = DBAPIError("INSERT ...", {}, _ErrorDelDriver(sqlstate))

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == status_esperado
    assert cuerpo["codigo"] == codigo_esperado


class _ViolacionDeRestriccion(Exception):
    """Error de asyncpg (p. ej. `UniqueViolationError`): trae el nombre de la restricción."""

    def __init__(self, restriccion: str) -> None:
        super().__init__(
            f'duplicate key value violates unique constraint "{restriccion}"'
        )
        self.constraint_name = restriccion


def _violacion_de(restriccion: str) -> IntegrityError:
    """`IntegrityError` como la arma SQLAlchemy sobre asyncpg: el error adaptado trae el
    `sqlstate` y su `__cause__` es el error de asyncpg con `constraint_name`."""
    adaptado = _ErrorDelDriver("23505")
    adaptado.__cause__ = _ViolacionDeRestriccion(restriccion)
    return IntegrityError("INSERT ...", {}, adaptado)


@pytest.mark.parametrize(
    ("restriccion", "cuerpo_esperado"),
    [
        (
            "uq_catalogo_recetas_nombre",
            {
                "codigo": "RECETA_CATALOGO_DUPLICADA",
                "mensaje": "Ya existe una receta de catálogo con ese nombre.",
            },
        ),
        (
            "uq_plantillas_planes_nombre",
            {
                "codigo": "PLANTILLA_DUPLICADA",
                "mensaje": "Ya existe una plantilla de plan con ese nombre.",
            },
        ),
        (
            "uq_tiempos_comida_dia_tipo",
            {
                "codigo": "TIEMPO_COMIDA_DUPLICADO",
                "mensaje": "El día ya tiene un tiempo de comida de ese tipo.",
            },
        ),
        (
            "uq_recetas_tiempo_nombre",
            {
                "codigo": "RECETA_DUPLICADA",
                "mensaje": "La receta ya está asignada a este tiempo de comida.",
            },
        ),
        (
            "uq_plantilla_dias_plantilla_numero",
            {
                "codigo": "PLANTILLA_DIA_DUPLICADO",
                "mensaje": "Ya existe un día con ese número en la plantilla.",
            },
        ),
        (
            "uq_plantilla_tiempos_comida_dia_tipo",
            {
                "codigo": "PLANTILLA_TIEMPO_COMIDA_DUPLICADO",
                "mensaje": "El día de la plantilla ya tiene un tiempo de comida de ese tipo.",
            },
        ),
    ],
    ids=["I-C1", "I-PL1", "I-D1", "I-T1", "plantilla-dia", "plantilla-tiempo"],
)
async def test_una_violacion_de_un_indice_de_negocio_responde_409_con_el_codigo_de_su_regla(
    restriccion, cuerpo_esperado
):
    # Arrange — la carrera que el dominio no ve la frena el índice; el cliente recibe el
    # mismo código que daría la regla de negocio (D2.1, como en catering).
    excepcion = _violacion_de(restriccion)

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 409
    assert cuerpo == cuerpo_esperado


async def test_una_violacion_de_una_restriccion_sin_codigo_de_negocio_responde_conflicto_de_datos():
    # Arrange — los días del plan nacen fijos (I-P): su índice no tiene regla de API propia
    excepcion = _violacion_de("uq_plan_dias_plan_numero")

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 409
    assert cuerpo == {
        "codigo": "CONFLICTO_DE_DATOS",
        "mensaje": MENSAJE_CONFLICTO_DE_DATOS,
    }


async def test_un_dbapi_error_que_no_es_de_conexion_responde_500_residual():
    # Arrange — p. ej. un SQL mal escrito: es un bug del servidor, no una caída
    excepcion = DBAPIError("SELEC 1", {}, Exception("syntax error"))

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 500
    assert cuerpo == {"codigo": "ERROR_INTERNO", "mensaje": MENSAJE_ERROR_INTERNO}


# ---------------------------------------------------------------------------
# Residual: 500 con mensaje fijo
# ---------------------------------------------------------------------------


async def test_una_excepcion_inesperada_responde_500_con_mensaje_fijo_sin_detalles():
    # Arrange
    excepcion = RuntimeError("password=secreto en la cadena de conexión")

    # Act
    status, cuerpo, _ = await _responder(excepcion)

    # Assert
    assert status == 500
    assert cuerpo == {"codigo": "ERROR_INTERNO", "mensaje": MENSAJE_ERROR_INTERNO}
    assert "secreto" not in MENSAJE_ERROR_INTERNO


def test_la_app_registra_el_manejador_residual_sobre_exception():
    # Act / Assert — Starlette solo instala el residual si la clave es `Exception`
    assert Exception in app.exception_handlers
