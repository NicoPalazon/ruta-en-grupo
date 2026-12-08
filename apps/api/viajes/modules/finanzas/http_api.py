"""Entrada HTTP de Finanzas."""

from fastapi import APIRouter

from .interface.catalogos import monedas_service
from .interface.catalogos import router as catalogos_router
from .interface.rutas import router as viajes_router

router = APIRouter()
router.include_router(viajes_router)
router.include_router(catalogos_router)

__all__ = ["router", "monedas_service"]


def finanzas_query_para(s):
    from .application.consultas import FinanzasQuery
    from .infrastructure.repositorios import SqlGastoRepositorio, SqlLiquidacionRepositorio
    return FinanzasQuery(SqlGastoRepositorio(s), SqlLiquidacionRepositorio(s))
