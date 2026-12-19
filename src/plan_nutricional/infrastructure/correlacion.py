"""Contexto de correlación (H3, R-13): un id que sigue a la petición o al mensaje de punta a punta.

- HTTP: `presentation/api/correlacion.py` lee `X-Correlation-Id`, lo valida y lo establece.
- Outbox: cada fila guarda el id del contexto (sin contexto, uno nuevo).
- Relay: lo publica como propiedad AMQP `correlation_id`.
- Consumidor: el `correlation_id` del mensaje (o su `message_id`) es el contexto del manejador,
  así los eventos que emite lo heredan.
- Logs: `FiltroDeCorrelacion` lo pone en cada registro (`%(correlation_id)s`).

`ContextVar` en lugar de un global: cada petición y cada mensaje corren en su propia tarea.
"""

import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import uuid4

CABECERA = "X-Correlation-Id"
FORMATO_DE_LOG = "%(asctime)s %(levelname)s [%(correlation_id)s] %(name)s: %(message)s"

_PATRON = re.compile(r"[A-Za-z0-9._-]{1,64}")
_actual: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def es_valido(valor: object) -> bool:
    # fullmatch: `$` aceptaría un salto de línea final.
    return isinstance(valor, str) and _PATRON.fullmatch(valor) is not None


def nuevo() -> str:
    return uuid4().hex


def valido_o_nuevo(valor: str | None) -> str:
    return valor if es_valido(valor) else nuevo()


def actual() -> str | None:
    return _actual.get()


@contextmanager
def establecer(identificador: str) -> Iterator[str]:
    """Fija el id mientras dura el bloque y restaura el anterior al salir (también con error)."""
    token = _actual.set(identificador)
    try:
        yield identificador
    finally:
        _actual.reset(token)


class FiltroDeCorrelacion(logging.Filter):
    """Pone `record.correlation_id` (o `-` sin contexto); va en el handler, no en el logger."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = actual() or "-"
        return True


def configurar_logging(nivel: str | int) -> None:
    """`basicConfig` con el id en el formato y el filtro en cada handler del logger raíz.

    El filtro va en el handler para que cualquier registro que llegue a él (también los de otros
    loggers que propagan) tenga el atributo antes de formatearse.
    """
    logging.basicConfig(level=nivel, format=FORMATO_DE_LOG)
    for handler in logging.getLogger().handlers:
        if not any(
            isinstance(filtro, FiltroDeCorrelacion) for filtro in handler.filters
        ):
            handler.addFilter(FiltroDeCorrelacion())
