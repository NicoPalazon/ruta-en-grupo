from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.infrastructure.db import sesion
from ....shared.infrastructure.eventos import bus
from ....shared.infrastructure.uow import SqlUnidadDeTrabajo
from ...nucleo.http_api import miembros_query
from ...nucleo.public_api import MiembrosQuery
from ...planificacion.http_api import actividades_desde_resultados, planificacion_query, ubicaciones_service
from ...planificacion.public_api import ActividadesDesdeResultados
from ..application.servicio import DecisionesQuery, DecisionesService
from ..infrastructure.lugares import UbicacionesLocales
from ..infrastructure.planificador import PlanificadorLocal
from ..infrastructure.repositorios import SqlComentarioRepositorio, SqlDecisionRepositorio, SqlEncuestaRepositorio, SqlPropuestaRepositorio


def decisiones_service(s: AsyncSession = Depends(sesion), plan: ActividadesDesdeResultados = Depends(actividades_desde_resultados), mq: MiembrosQuery = Depends(miembros_query)) -> DecisionesService:
    return DecisionesService(SqlPropuestaRepositorio(s), SqlEncuestaRepositorio(s), SqlDecisionRepositorio(s),
                             SqlComentarioRepositorio(s), SqlUnidadDeTrabajo(s), bus, PlanificadorLocal(plan), mq, UbicacionesLocales(ubicaciones_service(s)),
                             planificacion_query(s).existe_actividad)


def decisiones_query(s: AsyncSession = Depends(sesion)) -> DecisionesQuery:
    return DecisionesQuery(SqlDecisionRepositorio(s), SqlPropuestaRepositorio(s), UbicacionesLocales(ubicaciones_service(s)))
