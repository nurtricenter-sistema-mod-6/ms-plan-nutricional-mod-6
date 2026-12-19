"""Pruebas de integración del pipeline de errores (D2), la autenticación (S2), la
pertenencia por `paciente_id` (S4) y el `/health` (H2).

Todo pasa por la app FastAPI real sobre PostgreSQL, con el cliente de
`conftest.py`: autenticación activada y token de `admin` por defecto. Cada test
que necesita otro usuario manda su propio token con `emitir_token`.

- **Ningún 500 por entrada del cliente**: un catálogo de peticiones malformadas
  debe responder 4xx con el cuerpo `{codigo, mensaje}`. Incluye los casos que la base
  rechaza: nombre duplicado en catálogo o plantilla (restricción única),
  textos más largos que su columna y números que desbordan `Numeric(10,2)`.
- **Seguridad**: 401 sin token, 403 por rol, 403 de paciente sin `paciente_id` o
  sobre un plan ajeno, y 200 sobre el propio.
- **503 y 500 residual**: una base inalcanzable de verdad (puerto cerrado) y una
  app de prueba con una ruta que falla.
"""

import asyncio
import json
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from plan_nutricional.infrastructure.config.settings import settings
from plan_nutricional.infrastructure.messaging.manejadores import servicio_contratado
from plan_nutricional.infrastructure.persistence import get_db_session
from plan_nutricional.infrastructure.persistence.orm_models import RecetaCatalogoORM
from plan_nutricional.presentation.api.documentacion import opciones_de_documentacion
from plan_nutricional.presentation.api.exception_handlers import (
    MENSAJE_ERROR_INTERNO,
    manejar_error_de_base,
    register_exception_handlers,
)
from plan_nutricional.presentation.api.main import app
from tests.integration.conftest import cabecera, emitir_token
from tests.integration.test_planes_api_flujo_correcto import cuerpo_plan

pytestmark = pytest.mark.integration

URL_BASE_INALCANZABLE = (
    "postgresql+asyncpg://postgres:password@127.0.0.1:1/db_plan_nutricional"
)
URL_BROKER_INALCANZABLE = "amqp://guest:guest@127.0.0.1:1/"


async def _crear_plan(
    cliente, paciente_asesorado, paciente_id: str | None = None
) -> tuple[str, str]:
    """Crea (como admin) un plan de 15 días; devuelve (plan_id, paciente_id)."""
    paciente_id = await paciente_asesorado(paciente_id)
    respuesta = await cliente.post("/planes", json=cuerpo_plan(paciente_id))
    assert respuesta.status_code == 200
    return respuesta.json()["id"], paciente_id


def _cuerpo_receta_catalogo(nombre: str) -> dict:
    return {
        "nombre": nombre,
        "descripcion": "Desayuno alto en fibra",
        "instrucciones": "Mezclar y servir",
        "cantidad": "250",
        "unidad": "g",
    }


def _token_paciente(paciente_id: str) -> dict[str, str]:
    return cabecera(emitir_token("paciente", paciente_id=paciente_id))


def _assert_cuerpo_de_error(respuesta, status: int, codigo: str) -> None:
    assert respuesta.status_code == status, respuesta.text
    assert respuesta.json()["codigo"] == codigo
    assert set(respuesta.json()) == {"codigo", "mensaje"}
    assert respuesta.json()["mensaje"]


# ---------------------------------------------------------------------------
# D2 — ninguna entrada realista del cliente produce un 500
# ---------------------------------------------------------------------------


def _peticiones_malformadas(
    plan_id: str, paciente_id: str
) -> list[tuple[str, str, dict, int, str]]:
    """(método, ruta, kwargs de httpx, status esperado, codigo esperado)."""
    receta = {
        "nombre": "Avena",
        "descripcion": "d",
        "instrucciones": "i",
        "cantidad": "250",
        "unidad": "g",
    }
    tiempos = f"/planes/{plan_id}/dias/1/tiempos"
    recetas = f"{tiempos}/DESAYUNO/recetas"
    return [
        ("GET", "/planes/no-es-uuid", {}, 400, "ID_INVALIDO"),
        ("GET", "/planes/paciente/123", {}, 400, "ID_INVALIDO"),
        ("GET", "/catalogo-recetas/no-es-uuid", {}, 400, "ID_INVALIDO"),
        (
            "PATCH",
            "/planes/no-es-uuid/estado",
            {"json": {"nuevoEstado": "ACTIVO"}},
            400,
            "ID_INVALIDO",
        ),
        # D2: un id bien formado que no existe es 400 con el código de su entidad.
        (
            "GET",
            f"/catalogo-recetas/{uuid4()}",
            {},
            400,
            "RECETA_CATALOGO_NO_ENCONTRADA",
        ),
        ("GET", f"/plantillas/{uuid4()}", {}, 400, "PLANTILLA_NO_ENCONTRADA"),
        (
            "POST",
            "/planes",
            {"content": b"paciente", "headers": {"Content-Type": "text/plain"}},
            415,
            "TIPO_DE_CONTENIDO_NO_SOPORTADO",
        ),
        ("POST", "/planes", {}, 400, "SOLICITUD_INVALIDA"),
        (
            "POST",
            "/planes",
            {"content": b"{", "headers": {"Content-Type": "application/json"}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        ("POST", "/planes", {"json": []}, 400, "SOLICITUD_INVALIDA"),
        (
            "POST",
            "/planes",
            {"json": {**cuerpo_plan("123")}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            "/planes",
            {"json": {**cuerpo_plan(str(uuid4())), "fechaInicio": "mañana"}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            "/planes",
            {"json": {**cuerpo_plan(str(uuid4())), "duracionDias": "quince"}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        # Numeric(10,2): 100 000 000 ya no cabe en la columna.
        (
            "POST",
            "/planes",
            {
                "json": {
                    **cuerpo_plan(str(uuid4())),
                    "necesidad": {
                        "calorias": "100000000",
                        "proteinas": "1",
                        "grasas": "1",
                        "carbohidratos": "1",
                    },
                }
            },
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            "/planes",
            {
                "json": {
                    **cuerpo_plan(str(uuid4())),
                    "necesidad": {
                        "calorias": "NaN",
                        "proteinas": "1",
                        "grasas": "1",
                        "carbohidratos": "1",
                    },
                }
            },
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            "/planes",
            {"json": {**cuerpo_plan(paciente_id), "recomendacionTexto": "a\u0000b"}},
            400,
            "DATO_FUERA_DE_RANGO",
        ),
        (
            "POST",
            f"/planes/{plan_id}/dias/abc/tiempos",
            {"json": {"tipo": "CENA"}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            f"/planes/{plan_id}/dias/99999999999/tiempos",
            {"json": {"tipo": "CENA"}},
            400,
            "DIA_FUERA_DE_DURACION",
        ),
        ("DELETE", f"{tiempos}/BRUNCH", {}, 400, "SOLICITUD_INVALIDA"),
        (
            "POST",
            recetas,
            {"json": {**receta, "nombre": "x" * 201}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            recetas,
            {"json": {**receta, "unidad": "u" * 51}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        # Numeric(10,3): 10 000 000 ya no cabe en la columna de la porción.
        (
            "POST",
            recetas,
            {"json": {**receta, "cantidad": "10000000"}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "PATCH",
            f"/planes/{plan_id}/recomendacion",
            {"json": {"texto": 5}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "PATCH",
            f"/planes/{plan_id}/estado",
            {"json": {"nuevoEstado": "BORRADO"}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            "/catalogo-recetas",
            {"json": _cuerpo_receta_catalogo("x" * 201)},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            "/catalogo-recetas",
            {"json": {**_cuerpo_receta_catalogo("Ok"), "cantidad": "-1"}},
            400,
            "VALOR_INVALIDO",
        ),
        (
            "POST",
            "/plantillas",
            {"json": {"nombre": "x" * 201, "descripcion": "d", "duracionDias": 15}},
            400,
            "SOLICITUD_INVALIDA",
        ),
        (
            "POST",
            "/plantillas",
            {"json": {"nombre": "P", "descripcion": "d", "duracionDias": 7}},
            400,
            "VALOR_INVALIDO",
        ),
        # I-P1, I-P2: fecha extrema y paciente en ceros son 400 con su código, nunca 500 ni un 201.
        (
            "POST",
            "/planes",
            {"json": {**cuerpo_plan(str(uuid4())), "fechaInicio": "9999-12-31"}},
            400,
            "FECHA_INICIO_FUERA_DE_RANGO",
        ),
        (
            "POST",
            "/planes",
            {"json": cuerpo_plan("00000000-0000-0000-0000-000000000000")},
            400,
            "ID_INVALIDO",
        ),
        ("PUT", "/planes", {"json": {}}, 405, "METODO_NO_PERMITIDO"),
        ("GET", "/no-existe", {}, 404, "RECURSO_NO_ENCONTRADO"),
        # Sin redirección 307 por la barra final; ese path no existe.
        ("GET", "/planes/", {}, 404, "RECURSO_NO_ENCONTRADO"),
    ]


async def test_ninguna_peticion_malformada_del_cliente_devuelve_500(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id, paciente_id = await _crear_plan(cliente, paciente_asesorado)
    await cliente.post(f"/planes/{plan_id}/dias/1/tiempos", json={"tipo": "DESAYUNO"})
    peticiones = _peticiones_malformadas(plan_id, paciente_id)

    # Act
    resultados = [
        (metodo, ruta, await cliente.request(metodo, ruta, **kwargs), status, codigo)
        for metodo, ruta, kwargs, status, codigo in peticiones
    ]

    # Assert — se reúnen todos los fallos para verlos de una vez
    fallos = [
        f"{metodo} {ruta}: {respuesta.status_code} {respuesta.text[:160]}"
        for metodo, ruta, respuesta, status, codigo in resultados
        if respuesta.status_code >= 500
        or respuesta.status_code != status
        or respuesta.json().get("codigo") != codigo
        or set(respuesta.json()) != {"codigo", "mensaje"}
    ]
    assert not fallos, "\n".join(fallos)


async def test_un_valor_que_la_base_rechaza_devuelve_400_y_no_un_201_falso(
    cliente, paciente_asesorado
):
    """Un texto con un carácter NUL lo rechaza PostgreSQL (SQLSTATE 22): el cliente no
    recibe un 201 de algo que nunca se guardó."""
    # Arrange
    paciente_id = await paciente_asesorado()
    cuerpo = {**cuerpo_plan(paciente_id), "recomendacionTexto": "a\u0000b"}

    # Act
    respuesta = await cliente.post("/planes", json=cuerpo)

    # Assert
    _assert_cuerpo_de_error(respuesta, 400, "DATO_FUERA_DE_RANGO")
    assert (await cliente.get(f"/planes/paciente/{paciente_id}")).json() == []


async def test_un_valor_rechazado_por_la_base_en_una_modificacion_no_devuelve_un_204_falso(
    cliente,
    paciente_asesorado,
):
    # Arrange
    plan_id, _ = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.patch(
        f"/planes/{plan_id}/recomendacion", json={"texto": "a\u0000b"}
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 400, "DATO_FUERA_DE_RANGO")
    plan = (await cliente.get(f"/planes/{plan_id}")).json()
    assert plan["recomendacionTexto"] == cuerpo_plan("x")["recomendacionTexto"]


async def test_un_error_de_validacion_devuelve_400_y_nunca_422(cliente):
    # Act
    respuesta = await cliente.post("/planes", json={})

    # Assert
    _assert_cuerpo_de_error(respuesta, 400, "SOLICITUD_INVALIDA")
    assert "pacienteId" in respuesta.json()["mensaje"]


async def test_crear_una_receta_de_catalogo_con_un_nombre_ya_usado_devuelve_409(
    cliente,
):
    # Arrange
    nombre = f"Receta {uuid4()}"
    assert (
        await cliente.post("/catalogo-recetas", json=_cuerpo_receta_catalogo(nombre))
    ).status_code == 200

    # Act
    respuesta = await cliente.post(
        "/catalogo-recetas", json=_cuerpo_receta_catalogo(nombre)
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 409, "RECETA_CATALOGO_DUPLICADA")
    nombres = [r["nombre"] for r in (await cliente.get("/catalogo-recetas")).json()]
    assert nombres.count(nombre) == 1


async def test_una_violacion_real_del_indice_de_nombre_de_catalogo_responde_su_codigo_de_negocio(
    fabrica_sesion,
):
    """La carrera que el caso de uso no ve: dos inserciones con el mismo nombre llegan a la
    base. El `IntegrityError` real de asyncpg trae el nombre del índice y el pipeline responde
    `RECETA_CATALOGO_DUPLICADA`, no `CONFLICTO_DE_DATOS` (D2.1, como en catering)."""
    # Arrange
    nombre = f"Receta {uuid4()}"
    async with fabrica_sesion() as session:
        for _ in range(2):
            session.add(
                RecetaCatalogoORM(
                    nombre=nombre,
                    descripcion="d",
                    instrucciones="i",
                    porcion_cantidad=1,
                    porcion_unidad="g",
                )
            )
        with pytest.raises(IntegrityError) as violacion:
            await session.flush()
        await session.rollback()

    # Act
    respuesta = await manejar_error_de_base(None, violacion.value)

    # Assert
    assert respuesta.status_code == 409
    assert json.loads(respuesta.body) == {
        "codigo": "RECETA_CATALOGO_DUPLICADA",
        "mensaje": "Ya existe una receta de catálogo con ese nombre.",
    }


async def test_renombrar_una_receta_de_catalogo_con_el_nombre_de_otra_devuelve_409(
    cliente,
):
    # Arrange
    nombre_a, nombre_b = f"A {uuid4()}", f"B {uuid4()}"
    await cliente.post("/catalogo-recetas", json=_cuerpo_receta_catalogo(nombre_a))
    receta_b = (
        await cliente.post("/catalogo-recetas", json=_cuerpo_receta_catalogo(nombre_b))
    ).json()

    # Act
    respuesta = await cliente.patch(
        f"/catalogo-recetas/{receta_b['id']}", json=_cuerpo_receta_catalogo(nombre_a)
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 409, "RECETA_CATALOGO_DUPLICADA")
    assert (await cliente.get(f"/catalogo-recetas/{receta_b['id']}")).json()[
        "nombre"
    ] == nombre_b


async def test_actualizar_una_receta_de_catalogo_conservando_su_nombre_devuelve_200(
    cliente,
):
    """La propia receta no cuenta como duplicado de sí misma (comportamiento previo)."""
    # Arrange
    nombre = f"Receta {uuid4()}"
    receta = (
        await cliente.post("/catalogo-recetas", json=_cuerpo_receta_catalogo(nombre))
    ).json()

    # Act
    respuesta = await cliente.patch(
        f"/catalogo-recetas/{receta['id']}",
        json={**_cuerpo_receta_catalogo(nombre), "descripcion": "Nueva descripción"},
    )

    # Assert
    assert respuesta.status_code == 200
    assert respuesta.json()["descripcion"] == "Nueva descripción"


async def test_crear_una_plantilla_con_un_nombre_ya_usado_devuelve_409(cliente):
    # Arrange
    cuerpo = {
        "nombre": f"Plantilla {uuid4()}",
        "descripcion": "Base",
        "duracionDias": 15,
    }
    assert (await cliente.post("/plantillas", json=cuerpo)).status_code == 200

    # Act
    respuesta = await cliente.post("/plantillas", json=cuerpo)

    # Assert
    _assert_cuerpo_de_error(respuesta, 409, "PLANTILLA_DUPLICADA")


async def test_un_plan_inexistente_devuelve_400_con_cuerpo_codigo_y_mensaje(cliente):
    # Act — D2: un id bien formado que no existe es 400; el 404 es solo para un path
    respuesta = await cliente.get(f"/planes/{uuid4()}")

    # Assert
    _assert_cuerpo_de_error(respuesta, 400, "PLAN_NO_ENCONTRADO")


async def test_un_cuerpo_mayor_que_el_maximo_devuelve_413_sin_llegar_al_endpoint(
    cliente,
):
    # Arrange — un megabyte y un poco más
    cuerpo = b"{" + b" " * (1024 * 1024) + b"}"

    # Act
    respuesta = await cliente.post(
        "/planes", content=cuerpo, headers={"Content-Type": "application/json"}
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 413, "SOLICITUD_DEMASIADO_GRANDE")


# ---------------------------------------------------------------------------
# D2.1 / H2 — 503 con la base o el broker inalcanzables, y 500 residual
# ---------------------------------------------------------------------------


async def test_con_la_base_inalcanzable_un_endpoint_y_el_health_devuelven_503(cliente):
    # Arrange — una base real que no responde (puerto cerrado), no un doble
    motor = create_async_engine(URL_BASE_INALCANZABLE, poolclass=NullPool)
    fabrica = async_sessionmaker(bind=motor, expire_on_commit=False)

    async def _sesion_inalcanzable():
        async with fabrica() as session:
            yield session

    app.dependency_overrides[get_db_session] = _sesion_inalcanzable
    try:
        # Act
        respuesta = await cliente.get(f"/planes/{uuid4()}")
        salud = await cliente.get("/health")
    finally:
        await motor.dispose()

    # Assert
    _assert_cuerpo_de_error(respuesta, 503, "SERVICIO_NO_DISPONIBLE")
    assert salud.status_code == 503
    assert salud.json() == {
        "estado": "NO_DISPONIBLE",
        "componentes": [{"nombre": "baseDeDatos", "estado": "NO_DISPONIBLE"}],
    }


async def _terminar_conexion(motor, pid: int) -> None:
    """Corta en PostgreSQL la conexión `pid` desde otra conexión y espera a que desaparezca."""
    async with motor.connect() as otra:
        await otra.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
        for _ in range(50):
            sigue = await otra.execute(
                text("SELECT 1 FROM pg_stat_activity WHERE pid = :pid"), {"pid": pid}
            )
            if sigue.first() is None:
                return
            await asyncio.sleep(0.05)
    raise AssertionError(f"PostgreSQL no terminó la conexión {pid}")


@pytest.mark.parametrize(
    ("ruta", "cuerpo"),
    [
        ("/planes", lambda paciente_id: cuerpo_plan(paciente_id)),
        ("/catalogo-recetas", lambda _: _cuerpo_receta_catalogo(f"Avena {uuid4()}")),
        (
            "/plantillas",
            lambda _: {
                "nombre": f"Base {uuid4()}",
                "descripcion": "x",
                "duracionDias": 15,
            },
        ),
    ],
)
async def test_si_la_base_se_cae_al_confirmar_la_respuesta_es_503_y_no_un_200_falso(
    cliente, motor_test, ruta, cuerpo
):
    """El commit de `get_db_session` ocurre antes de responder (`scope="function"`).

    Se corta de verdad la conexión de la petición en PostgreSQL entre el handler y el
    commit. Con el scope por defecto el cliente ya habría recibido un 200 de algo que
    no se guardó. La sesión vive en una transacción propia que nunca se confirma.
    """
    # Arrange
    conexion = await motor_test.connect()
    await conexion.begin()
    pid = (await conexion.execute(text("SELECT pg_backend_pid()"))).scalar_one()
    fabrica = async_sessionmaker(
        bind=conexion, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )
    # I-P8: el plan necesita el asesoramiento en esta misma transacción, que es otra que la del cliente.
    paciente_id = str(uuid4())
    async with fabrica() as sesion:
        await servicio_contratado(
            sesion,
            {
                "contratoId": str(uuid4()),
                "pacienteId": paciente_id,
                "tipoServicio": "ASESORAMIENTO",
                "fechaInicio": "2026-01-01",
            },
        )
        await sesion.commit()

    async def _sesion_que_pierde_la_base_al_confirmar():
        async with fabrica() as session:
            try:
                yield session
                await _terminar_conexion(motor_test, pid)
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    sesion_de_test = app.dependency_overrides[get_db_session]
    app.dependency_overrides[get_db_session] = _sesion_que_pierde_la_base_al_confirmar
    try:
        # Act
        respuesta = await cliente.post(ruta, json=cuerpo(paciente_id))
    finally:
        app.dependency_overrides[get_db_session] = sesion_de_test
        await conexion.invalidate()
        await conexion.close()

    # Assert
    _assert_cuerpo_de_error(respuesta, 503, "SERVICIO_NO_DISPONIBLE")


async def _health_con_broker(cliente, url_broker: str):
    """Pide /health con `RABBITMQ_URL` fijado y lo restaura después (configuración real)."""
    anterior = settings.rabbitmq_url
    settings.rabbitmq_url = url_broker
    try:
        return await cliente.get("/health", headers={"Authorization": ""})
    finally:
        settings.rabbitmq_url = anterior


async def test_el_health_con_base_y_sin_broker_configurado_devuelve_200(cliente):
    # Arrange — sin RABBITMQ_URL (desarrollo local) solo se comprueba la base
    url_broker = ""

    # Act
    respuesta = await _health_con_broker(cliente, url_broker)

    # Assert — Consul llama sin token; H2: cuerpo común {estado, componentes}
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "estado": "DISPONIBLE",
        "componentes": [{"nombre": "baseDeDatos", "estado": "DISPONIBLE"}],
    }


async def test_el_health_con_el_broker_configurado_e_inalcanzable_devuelve_503(cliente):
    # Arrange — H2: un broker real que no responde (puerto cerrado)
    url_broker = URL_BROKER_INALCANZABLE

    # Act
    respuesta = await _health_con_broker(cliente, url_broker)

    # Assert — dice cuál componente falla, sin descripciones
    assert respuesta.status_code == 503
    assert respuesta.json() == {
        "estado": "NO_DISPONIBLE",
        "componentes": [
            {"nombre": "baseDeDatos", "estado": "DISPONIBLE"},
            {"nombre": "broker", "estado": "NO_DISPONIBLE"},
        ],
    }


async def test_una_excepcion_no_controlada_devuelve_500_con_mensaje_fijo_y_sin_detalles():
    # Arrange — app de prueba con el mismo pipeline y una ruta que falla
    app_de_prueba = FastAPI()
    register_exception_handlers(app_de_prueba)

    @app_de_prueba.get("/falla")
    async def _falla():
        raise RuntimeError("password=secreto")

    transporte = ASGITransport(app=app_de_prueba, raise_app_exceptions=False)

    # Act
    async with AsyncClient(
        transport=transporte, base_url="http://test"
    ) as cliente_de_prueba:
        respuesta = await cliente_de_prueba.get("/falla")

    # Assert
    _assert_cuerpo_de_error(respuesta, 500, "ERROR_INTERNO")
    assert respuesta.json()["mensaje"] == MENSAJE_ERROR_INTERNO
    assert "secreto" not in respuesta.text


# ---------------------------------------------------------------------------
# R-10 — sin documentación anónima fuera de development
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ruta", ["/docs", "/redoc", "/openapi.json"])
async def test_fuera_de_development_la_documentacion_responde_404_con_codigo_y_mensaje(
    ruta,
):
    # Arrange — app con las opciones que usa main.py cuando APP_ENV=docker
    app_de_prueba = FastAPI(**opciones_de_documentacion("docker"))
    register_exception_handlers(app_de_prueba)
    transporte = ASGITransport(app=app_de_prueba)

    # Act
    async with AsyncClient(
        transport=transporte, base_url="http://test"
    ) as cliente_de_prueba:
        respuesta = await cliente_de_prueba.get(ruta)

    # Assert
    _assert_cuerpo_de_error(respuesta, 404, "RECURSO_NO_ENCONTRADO")


# ---------------------------------------------------------------------------
# S2 — autenticación activada por defecto
# ---------------------------------------------------------------------------


async def test_una_llamada_directa_sin_token_devuelve_401_no_autenticado(cliente):
    # Act
    respuesta = await cliente.get("/planes", headers={"Authorization": ""})

    # Assert
    _assert_cuerpo_de_error(respuesta, 401, "NO_AUTENTICADO")
    assert respuesta.headers["www-authenticate"] == "Bearer"


async def test_un_token_firmado_con_otro_secreto_devuelve_401(cliente):
    # Arrange
    import jwt

    token = jwt.encode(
        {
            "sub": "x",
            "rol": "admin",
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "exp": 4102444800,
        },
        "otro-secreto-de-al-menos-32-caracteres!!",
        algorithm="HS256",
    )

    # Act
    respuesta = await cliente.get("/planes", headers=cabecera(token))

    # Assert
    _assert_cuerpo_de_error(respuesta, 401, "NO_AUTENTICADO")


@pytest.mark.parametrize(
    ("rol", "metodo", "ruta"),
    [
        ("paciente", "POST", "/planes"),
        ("cocina", "GET", "/planes"),
        ("paciente", "GET", "/catalogo-recetas"),
        ("paciente", "GET", "/plantillas"),
        ("repartidor", "POST", "/catalogo-recetas"),
    ],
)
async def test_un_rol_sin_permiso_devuelve_403_acceso_denegado(
    cliente, rol, metodo, ruta
):
    # Act
    respuesta = await cliente.request(
        metodo,
        ruta,
        json={},
        headers=cabecera(emitir_token(rol, paciente_id=str(uuid4()))),
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


async def test_un_claim_rol_que_no_es_texto_devuelve_403_y_no_500(cliente):
    # Act
    respuesta = await cliente.get("/planes", headers=cabecera(emitir_token(["admin"])))

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


# ---------------------------------------------------------------------------
# S4 / D7 — pertenencia por el claim `paciente_id`
# ---------------------------------------------------------------------------


async def test_un_paciente_en_el_listado_global_de_planes_devuelve_403(cliente):
    # Act — D7: GET /planes solo para admin y nutricionista
    respuesta = await cliente.get("/planes", headers=_token_paciente(str(uuid4())))

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


async def test_un_nutricionista_lista_los_planes_activos(cliente, paciente_asesorado):
    # Arrange
    plan_id, _ = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.get(
        "/planes", headers=cabecera(emitir_token("nutricionista"))
    )

    # Assert
    assert respuesta.status_code == 200
    assert plan_id in [p["id"] for p in respuesta.json()]


async def test_un_paciente_sin_claim_paciente_id_devuelve_403(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id, _ = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.get(
        f"/planes/{plan_id}", headers=cabecera(emitir_token("paciente"))
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


async def test_un_paciente_sin_claim_sobre_un_plan_inexistente_devuelve_403_antes_que_400(
    cliente,
):
    # Act — sin claim no puede probar pertenencia de nada: no se revela si el plan existe
    respuesta = await cliente.get(
        f"/planes/{uuid4()}", headers=cabecera(emitir_token("paciente"))
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


async def test_un_paciente_que_pide_el_plan_de_otro_paciente_devuelve_403(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id, _ = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.get(
        f"/planes/{plan_id}", headers=_token_paciente(str(uuid4()))
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


async def test_un_paciente_que_pide_los_planes_de_otro_paciente_devuelve_403(
    cliente, paciente_asesorado
):
    # Arrange
    _, paciente_id = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.get(
        f"/planes/paciente/{paciente_id}", headers=_token_paciente(str(uuid4()))
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


async def test_un_paciente_sobre_un_plan_inexistente_devuelve_400(cliente):
    # Act — primero se carga (400) y después se comprueba la pertenencia
    respuesta = await cliente.get(
        f"/planes/{uuid4()}", headers=_token_paciente(str(uuid4()))
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 400, "PLAN_NO_ENCONTRADO")


async def test_un_paciente_lee_su_propio_plan_y_su_listado(cliente, paciente_asesorado):
    # Arrange
    plan_id, paciente_id = await _crear_plan(cliente, paciente_asesorado)
    token = _token_paciente(paciente_id)

    # Act
    plan = await cliente.get(f"/planes/{plan_id}", headers=token)
    listado = await cliente.get(f"/planes/paciente/{paciente_id}", headers=token)

    # Assert
    assert plan.status_code == 200
    assert plan.json()["id"] == plan_id
    assert listado.status_code == 200
    assert [p["id"] for p in listado.json()] == [plan_id]


async def test_un_paciente_no_puede_modificar_ni_su_propio_plan(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id, paciente_id = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.patch(
        f"/planes/{plan_id}/recomendacion",
        json={"texto": "Otra"},
        headers=_token_paciente(paciente_id),
    )

    # Assert
    _assert_cuerpo_de_error(respuesta, 403, "ACCESO_DENEGADO")


async def test_un_nutricionista_lee_el_plan_de_cualquier_paciente(
    cliente, paciente_asesorado
):
    # Arrange
    plan_id, _ = await _crear_plan(cliente, paciente_asesorado)

    # Act
    respuesta = await cliente.get(
        f"/planes/{plan_id}", headers=cabecera(emitir_token("nutricionista"))
    )

    # Assert
    assert respuesta.status_code == 200
