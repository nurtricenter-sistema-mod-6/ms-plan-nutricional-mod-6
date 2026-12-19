"""Middleware `CorrelacionDeSolicitud` (H3), invocado como ASGI puro: sin cliente HTTP ni base.

Que la app real lo tenga instalado (y que también los errores traigan la cabecera) lo cubre
`tests/integration/test_correlacion_api.py`.
"""

from plan_nutricional.infrastructure.correlacion import actual, es_valido
from plan_nutricional.presentation.api.correlacion import CorrelacionDeSolicitud


class _AppQueResponde:
    """App ASGI mínima: anota el id del contexto y responde 200 con las cabeceras dadas."""

    def __init__(self, cabeceras: list[tuple[bytes, bytes]] | None = None) -> None:
        self.id_en_contexto: str | None = None
        self.scope: dict | None = None
        self._cabeceras = cabeceras or []

    async def __call__(self, scope, receive, send) -> None:
        self.id_en_contexto = actual()
        self.scope = scope
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": list(self._cabeceras),
            }
        )
        await send({"type": "http.response.body", "body": b"{}"})


def _scope(cabeceras: dict[str, str] | None = None, tipo: str = "http") -> dict:
    return {
        "type": tipo,
        "method": "GET",
        "path": "/planes",
        "headers": [
            (k.lower().encode(), v.encode()) for k, v in (cabeceras or {}).items()
        ],
    }


async def _invocar(
    scope: dict, app: _AppQueResponde | None = None
) -> tuple[_AppQueResponde, dict]:
    app = app or _AppQueResponde()
    enviados: list[dict] = []

    async def recibir():
        return {"type": "http.request", "body": b""}

    async def enviar(mensaje):
        enviados.append(mensaje)

    await CorrelacionDeSolicitud(app)(scope, recibir, enviar)
    inicio = next(m for m in enviados if m["type"] == "http.response.start")
    return app, {k.decode(): v.decode() for k, v in inicio["headers"]}


async def test_id_valido_en_la_cabecera_se_devuelve_en_la_respuesta():
    # Act
    _, cabeceras = await _invocar(_scope({"X-Correlation-Id": "pedido-42"}))

    # Assert
    assert cabeceras["x-correlation-id"] == "pedido-42"


async def test_id_valido_queda_como_contexto_mientras_corre_la_app():
    # Act
    app, _ = await _invocar(_scope({"X-Correlation-Id": "pedido-42"}))

    # Assert
    assert app.id_en_contexto == "pedido-42"
    assert actual() is None


async def test_sin_cabecera_se_genera_un_id_valido_y_es_el_del_contexto():
    # Act
    app, cabeceras = await _invocar(_scope())

    # Assert
    assert es_valido(cabeceras["x-correlation-id"])
    assert app.id_en_contexto == cabeceras["x-correlation-id"]


async def test_id_invalido_se_reemplaza_por_uno_nuevo():
    # Act
    _, cabeceras = await _invocar(_scope({"X-Correlation-Id": "x" * 65}))

    # Assert
    assert cabeceras["x-correlation-id"] != "x" * 65
    assert es_valido(cabeceras["x-correlation-id"])


async def test_una_cabecera_que_ya_traia_la_respuesta_se_reemplaza_sin_duplicarla():
    # Arrange
    app = _AppQueResponde(
        [(b"x-correlation-id", b"otro"), (b"content-type", b"application/json")]
    )

    # Act
    _, cabeceras = await _invocar(_scope({"X-Correlation-Id": "pedido-42"}), app)

    # Assert
    assert cabeceras == {
        "x-correlation-id": "pedido-42",
        "content-type": "application/json",
    }


async def test_el_id_queda_en_el_estado_de_la_solicitud():
    # Act
    app, _ = await _invocar(_scope({"X-Correlation-Id": "pedido-42"}))

    # Assert — lo lee el manejador del 500, que corre fuera de este middleware
    assert app.scope["state"]["correlation_id"] == "pedido-42"


async def test_un_scope_que_no_es_http_pasa_sin_tocarlo():
    # Arrange
    llamado = {}

    async def app(scope, receive, send):
        llamado["contexto"] = actual()

    # Act
    await CorrelacionDeSolicitud(app)({"type": "lifespan"}, None, None)

    # Assert
    assert llamado == {"contexto": None}
