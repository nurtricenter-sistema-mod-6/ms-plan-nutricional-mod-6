from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from plan_nutricional.infrastructure.config.settings import settings

engine = create_async_engine(settings.database_url, echo=False, future=True)

AsyncSessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Sesión de una petición: commit al salir y rollback si hay excepción.

    Se declara siempre con `Depends(get_db_session, scope="function")`: así el commit ocurre
    antes de enviar la respuesta. Con el scope por defecto ("request") corre después, y si
    PostgreSQL rechazara el commit el cliente ya habría recibido un 200 de algo que no se guardó.
    """
    async with AsyncSessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
