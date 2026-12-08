from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.infrastructure.db import sesion
from ...identidad.http_api import usuario_actual
from ...identidad.public_api import UsuarioAutenticado
from ..application.catalogos import ClasificacionesService, MonedasDelSistema, MonedasService
from ..infrastructure.catalogos import SqlClasificacionesRepositorio, SqlMonedaRepositorio
from .esquemas import CatalogoSalida

router = APIRouter(tags=["catálogos de finanzas"])


def monedas_service(s: AsyncSession = Depends(sesion)) -> MonedasDelSistema:
    return MonedasService(SqlMonedaRepositorio(s))


@router.get("/monedas", response_model=list[CatalogoSalida], summary="Monedas admitidas")
async def monedas(_: UsuarioAutenticado = Depends(usuario_actual), catalogo: MonedasDelSistema = Depends(monedas_service)):
    return await catalogo.listar()


def clasificaciones_service(s: AsyncSession = Depends(sesion)) -> ClasificacionesService:
    return ClasificacionesService(SqlClasificacionesRepositorio(s))


@router.get("/categorias-gasto", response_model=list[CatalogoSalida], summary="Categorías de gasto")
async def categorias(_: UsuarioAutenticado = Depends(usuario_actual), catalogo: ClasificacionesService = Depends(clasificaciones_service)):
    return await catalogo.categorias()


@router.get("/criterios-division", response_model=list[CatalogoSalida], summary="Criterios para dividir un gasto")
async def criterios(_: UsuarioAutenticado = Depends(usuario_actual), catalogo: ClasificacionesService = Depends(clasificaciones_service)):
    return await catalogo.criterios()
