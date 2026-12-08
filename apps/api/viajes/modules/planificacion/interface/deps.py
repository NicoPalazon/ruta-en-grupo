from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.infrastructure.db import sesion
from ....shared.infrastructure.eventos import bus
from ....shared.infrastructure.uow import SqlUnidadDeTrabajo
from ...nucleo.http_api import miembros_query
from ...nucleo.public_api import MiembrosQuery
from ..application.servicio import PlanificacionQuery, PlanificacionService
from ..application.ubicaciones import UbicacionesService
from ..infrastructure.lugares import SqlLugarRepositorio
from ..infrastructure.repositorios import (
    SqlItinerarioRepositorio,
    SqlParticipacionRepositorio,
    SqlPuntoEncuentroRepositorio,
    SqlReservaRepositorio,
    SqlTareaRepositorio,
)


def ubicaciones_service(s: AsyncSession = Depends(sesion)) -> UbicacionesService:
    return UbicacionesService(SqlLugarRepositorio(s), SqlUnidadDeTrabajo(s), bus)


def planificacion_service(s: AsyncSession = Depends(sesion), mq: MiembrosQuery = Depends(miembros_query)) -> PlanificacionService:
    from ...decisiones.http_api import decisiones_query
    from ...finanzas.http_api import monedas_service
    dq = decisiones_query(s)
    return PlanificacionService(SqlItinerarioRepositorio(s), SqlParticipacionRepositorio(s), SqlReservaRepositorio(s),
                                SqlTareaRepositorio(s), SqlPuntoEncuentroRepositorio(s), mq, dq, SqlUnidadDeTrabajo(s), bus, ubicaciones_service(s), monedas_service(s))


def planificacion_query(s: AsyncSession = Depends(sesion)) -> PlanificacionQuery:
    return PlanificacionQuery(SqlItinerarioRepositorio(s), SqlPuntoEncuentroRepositorio(s), SqlReservaRepositorio(s), ubicaciones_service(s))


def actividades_desde_resultados(s: AsyncSession = Depends(sesion), mq: MiembrosQuery = Depends(miembros_query)):
    from ..application.resultados import ActividadesDesdeResultados
    return ActividadesDesdeResultados(SqlItinerarioRepositorio(s), SqlParticipacionRepositorio(s), SqlPuntoEncuentroRepositorio(s), mq)
