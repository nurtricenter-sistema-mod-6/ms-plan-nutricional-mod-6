"""`X-Correlation-Id` en cada petición HTTP (H3, R-13).

Middleware ASGI puro, el más externo de los registrados con `add_middleware`:

- toma la cabecera si cumple `^[A-Za-z0-9._-]{1,64}$`; si falta o no cumple, genera uno nuevo
  (nunca rechaza la petición);
- lo establece como contexto mientras corre la app (logs y filas de outbox lo heredan);
- lo devuelve en la respuesta, también en los errores (401, 404, 413, 415…);
- lo deja en `scope["state"]["correlation_id"]`: el 500 lo responde `ServerErrorMiddleware`,
  que envuelve a este middleware, y su manejador lo lee de ahí.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from plan_nutricional.infrastructure.correlacion import (
    CABECERA,
    establecer,
    valido_o_nuevo,
)

CLAVE_EN_ESTADO = "correlation_id"
_CABECERA = CABECERA.lower().encode("latin-1")


def _leer_cabecera(scope: Scope) -> str | None:
    for clave, valor in scope.get("headers", ()):
        if clave.lower() == _CABECERA:
            return valor.decode("latin-1")
    return None


class CorrelacionDeSolicitud:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        identificador = valido_o_nuevo(_leer_cabecera(scope))
        scope.setdefault("state", {})[CLAVE_EN_ESTADO] = identificador
        valor = identificador.encode("latin-1")

        async def enviar(mensaje: Message) -> None:
            if mensaje["type"] == "http.response.start":
                cabeceras = [
                    (k, v)
                    for k, v in mensaje.get("headers", [])
                    if k.lower() != _CABECERA
                ]
                cabeceras.append((_CABECERA, valor))
                mensaje = {**mensaje, "headers": cabeceras}
            await send(mensaje)

        with establecer(identificador):
            await self._app(scope, receive, enviar)
