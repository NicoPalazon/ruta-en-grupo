"""App FastAPI: monolito modular. Un router por módulo del modelo conceptual (CONTEXT.md §4).

La aplicación usa public_api; la composición externa usa http_api.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .modules.decisiones import http_api as decisiones
from .modules.finanzas import http_api as finanzas
from .modules.identidad import http_api as identidad
from .modules.mapa import http_api as mapa
from .modules.nucleo import http_api as nucleo
from .modules.planificacion import http_api as planificacion
from .modules.tiempo_real import http_api as tiempo_real
from .shared.infrastructure import db
from .shared.infrastructure.config import config
from .shared.interface.http import RESPUESTAS_DE_ERROR, registrar_manejadores
from .shared.interface.origen import registrar_control_de_origen

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def migrar() -> None:
    """alembic upgrade head (sincrónico: corre en un thread al iniciar)."""
    from alembic import command
    from alembic.config import Config as AlembicConfig

    raiz = Path(__file__).resolve().parent.parent
    cfg = AlembicConfig(str(raiz / "alembic.ini"))
    cfg.set_main_option("script_location", str(raiz / "migrations"))
    command.upgrade(cfg, "head")


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    try:
        # La conexión mantiene un lock de sesión de PostgreSQL, sin transacción abierta.
        # Se rechaza un segundo proceso sobre la misma DB antes de servir tráfico o migrar.
        async with db.engine().connect() as exclusiva:
            adquirida = (await exclusiva.execute(text("select pg_try_advisory_lock(653821004, 1)"))).scalar_one()
            await exclusiva.commit()
            if not adquirida:
                raise RuntimeError("Ubicación V1 admite un solo proceso FastAPI por base de datos")
            try:
                if config().migrar_al_iniciar:
                    await asyncio.to_thread(migrar)
                    revision = (await exclusiva.execute(text("select version_num from plataforma.alembic_version"))).scalar_one()
                    await exclusiva.commit()
                    logging.getLogger(__name__).info("ALEMBIC_REVISION=%s", revision)
                await tiempo_real.iniciar()
                yield
            finally:
                await tiempo_real.detener()
                await exclusiva.execute(text("select pg_advisory_unlock(653821004, 1)"))
                await exclusiva.commit()
    finally:
        await db.cerrar()


def crear_app() -> FastAPI:
    app = FastAPI(
        title="Organizador de viajes grupales",
        version="0.2.0",
        description="API del TP de Arquitectura de Aplicaciones Web. Montos en centavos; errores en application/problem+json.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=ciclo_de_vida,
    )
    app.add_middleware(CORSMiddleware, allow_origins=config().cors_origenes, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
    registrar_manejadores(app)
    registrar_control_de_origen(app, config().cors_origenes)
    for m in (identidad, nucleo, decisiones, planificacion, finanzas, mapa, tiempo_real):
        app.include_router(m.router, prefix="/api/v1", responses=RESPUESTAS_DE_ERROR)

    @app.get("/health/live", tags=["salud"])
    async def live():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["salud"])
    async def ready():
        async with db.engine().connect() as c:
            await c.execute(text("select 1"))
        return {"status": "ok"}

    @app.get("/health/tiempo-real", tags=["salud"])
    async def metricas_tiempo_real():
        return tiempo_real.metricas()

    return app


app = crear_app()
