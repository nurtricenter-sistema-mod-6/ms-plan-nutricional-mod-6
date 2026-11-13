"""Health check que usa Consul (H2): la instancia está sana si llega a su base y a su broker.

- Base: `SELECT 1` con la misma sesión que usan los endpoints.
- Broker: solo si `RABBITMQ_URL` está configurado (sin él no arrancan ni el relay del outbox ni
  el consumidor, así que no hay broker del que depender): se abre y se cierra una conexión.

Cualquiera de los dos caído ⇒ 503 `SERVICIO_NO_DISPONIBLE` con el cuerpo común de error.
"""
import logging

import aio_pika
from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from plan_nutricional.infrastructure.config import settings
from plan_nutricional.infrastructure.persistence.database import get_db_session
from plan_nutricional.presentation.api.exception_handlers import (
    MENSAJE_SERVICIO_NO_DISPONIBLE,
    ErrorHttp,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])

_TIMEOUT_BROKER_SEGUNDOS = 3


def _no_disponible() -> ErrorHttp:
    return ErrorHttp(
        status.HTTP_503_SERVICE_UNAVAILABLE, "SERVICIO_NO_DISPONIBLE", MENSAJE_SERVICIO_NO_DISPONIBLE
    )


async def _broker_disponible(url: str) -> bool:
    try:
        conexion = await aio_pika.connect(url, timeout=_TIMEOUT_BROKER_SEGUNDOS)
    except Exception as error:  # noqa: BLE001 — cualquier fallo es "broker no disponible"
        logger.warning("Health: RabbitMQ no disponible (%r)", error)
        return False
    await conexion.close()
    return True


@router.get("/health")
async def health(session: AsyncSession = Depends(get_db_session)) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as error:  # noqa: BLE001
        logger.warning("Health: base de datos no disponible (%r)", error)
        raise _no_disponible()
    if settings.rabbitmq_url and not await _broker_disponible(settings.rabbitmq_url):
        raise _no_disponible()
    return {"status": "ok", "servicio": "ms-plan-nutricional"}
