"""Acceso a datos: SQLAlchemy 2.0 async (asyncpg).

Cada módulo define sus tablas en su propio schema de Postgres (CONTEXT.md §11) con SQLAlchemy
Core; los repositorios mapean filas ↔ dominio a mano, así el dominio no conoce el ORM.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from .config import config

_engine: AsyncEngine | None = None
_fabrica: async_sessionmaker[AsyncSession] | None = None


def metadata_de(schema: str) -> MetaData:
    return MetaData(schema=schema)


def engine() -> AsyncEngine:
    global _engine, _fabrica
    if _engine is None:
        _engine = create_async_engine(config().database_url, pool_size=10, max_overflow=10, pool_pre_ping=True)
        _fabrica = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def fabrica_sesiones() -> async_sessionmaker[AsyncSession]:
    engine()
    assert _fabrica is not None
    return _fabrica


async def sesion() -> AsyncIterator[AsyncSession]:
    """Dependencia de FastAPI: una sesión (y una transacción) por request."""
    async with fabrica_sesiones()() as s:
        try:
            yield s
        except Exception:
            await s.rollback()
            raise


async def cerrar() -> None:
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None
