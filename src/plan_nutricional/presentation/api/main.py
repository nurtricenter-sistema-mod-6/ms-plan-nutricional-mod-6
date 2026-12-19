import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from plan_nutricional.infrastructure.config import settings
from plan_nutricional.infrastructure.correlacion import configurar_logging
from plan_nutricional.presentation.api.correlacion import CorrelacionDeSolicitud
from plan_nutricional.presentation.api.documentacion import opciones_de_documentacion
from plan_nutricional.presentation.api.exception_handlers import (
    register_exception_handlers,
)
from plan_nutricional.presentation.api.limites import LimitesDeSolicitud
from plan_nutricional.presentation.api.security import proteger

# H3: cada línea de log lleva `[<correlation_id>]` (o `[-]` fuera de una petición o mensaje).
configurar_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("ms-plan-nutricional iniciando (env=%s)", settings.app_env)
    # Import diferido: la app (y sus tests) se construyen sin tocar broker ni Consul.
    from plan_nutricional.infrastructure.persistence.database import AsyncSessionFactory

    procesos = []
    registro = None
    if settings.rabbitmq_url:
        from plan_nutricional.infrastructure.messaging.consumidor import (
            ConsumidorEventos,
        )
        from plan_nutricional.infrastructure.messaging.manejadores import MANEJADORES
        from plan_nutricional.infrastructure.messaging.outbox_relay import OutboxRelay

        procesos = [
            OutboxRelay(
                AsyncSessionFactory,
                settings.rabbitmq_url,
                settings.rabbitmq_exchange,
                settings.outbox_intervalo_segundos,
            ),
            ConsumidorEventos(
                AsyncSessionFactory,
                settings.rabbitmq_url,
                settings.rabbitmq_exchange,
                settings.rabbitmq_cola,
                MANEJADORES,
            ),
        ]
    if settings.consul_url:
        from plan_nutricional.infrastructure.discovery.consul import RegistroConsul

        registro = RegistroConsul(
            settings.consul_url,
            settings.servicio_nombre,
            settings.servicio_puerto,
            direccion=settings.servicio_direccion or None,
            reintento_segundos=settings.consul_reregistro_segundos,
        )
        registro.iniciar()
    for proceso in procesos:
        proceso.iniciar()
    yield
    for proceso in procesos:
        await proceso.detener()
    if registro is not None:
        await registro.desregistrar()
    logger.info("ms-plan-nutricional detenido")


app = FastAPI(
    title="ms-plan-nutricional — NUR-TRICENTER",
    version="0.2.0",
    lifespan=lifespan,
    # `/planes/` responde 404 JSON, no una redirección 307 sin cuerpo (A5).
    redirect_slashes=False,
    # R-10: /docs, /redoc y /openapi.json solo con APP_ENV=development.
    **opciones_de_documentacion(settings.app_env),
)

register_exception_handlers(app)
# 413 y 415 antes de llegar al endpoint (D2.1).
app.add_middleware(LimitesDeSolicitud, max_bytes=settings.max_tamano_solicitud_bytes)
# H3: registrado el último, es el más externo de los middlewares propios; el 413/415 de
# LimitesDeSolicitud también lleva X-Correlation-Id.
app.add_middleware(CorrelacionDeSolicitud)

# ── Routers ────────────────────────────────────────────────────────────────────

from plan_nutricional.presentation.api.routers.catalogo_recetas import (  # noqa: E402
    router as catalogo_recetas_router,
)
from plan_nutricional.presentation.api.routers.health import router as health_router  # noqa: E402
from plan_nutricional.presentation.api.routers.planes import router as planes_router  # noqa: E402
from plan_nutricional.presentation.api.routers.plantillas import (  # noqa: E402
    router as plantillas_router,
)

# Roles (claim `rol` del JWT): el nutricionista gestiona; el paciente solo consulta sus planes.
_STAFF = ("admin", "nutricionista")

app.include_router(health_router)
app.include_router(
    planes_router,
    dependencies=[Depends(proteger(lectura=(*_STAFF, "paciente"), escritura=_STAFF))],
)
app.include_router(
    catalogo_recetas_router,
    dependencies=[Depends(proteger(lectura=_STAFF, escritura=_STAFF))],
)
app.include_router(
    plantillas_router,
    dependencies=[Depends(proteger(lectura=_STAFF, escritura=_STAFF))],
)
