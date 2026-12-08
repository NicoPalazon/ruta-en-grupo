"""Composición del módulo y dependencias de membresía (tenancy por viaje, CONTEXT.md §2.5)."""

from __future__ import annotations

from fastapi import Depends, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.domain.errores import prohibido
from ....shared.infrastructure.config import config
from ....shared.infrastructure.db import sesion
from ....shared.infrastructure.eventos import bus
from ....shared.infrastructure.uow import SqlUnidadDeTrabajo
from ...identidad.http_api import usuario_actual, usuarios_query, usuarios_query_para
from ...identidad.public_api import UsuarioAutenticado, UsuariosQuery
from ..application.configuracion import ConfiguracionViajeService
from ..application.miembros import MiembroContexto, MiembrosQuery
from ..application.puertos import CatalogoLugaresMapa
from ..application.viajes import ViajesService
from ..infrastructure.lugares_mapa import SqlCatalogoLugaresMapa
from ..infrastructure.repositorios import SqlEnlaceInvitacionRepositorio, SqlViajeRepositorio


def miembros_query(s: AsyncSession = Depends(sesion), uq: UsuariosQuery = Depends(usuarios_query)) -> MiembrosQuery:
    return MiembrosQuery(SqlViajeRepositorio(s), uq)


def configuracion_viaje(s: AsyncSession = Depends(sesion)) -> ConfiguracionViajeService:
    return ConfiguracionViajeService(SqlViajeRepositorio(s))


def lugares_mapa(s: AsyncSession = Depends(sesion)) -> CatalogoLugaresMapa:
    return SqlCatalogoLugaresMapa(s)


def viajes_service(s: AsyncSession = Depends(sesion), mq: MiembrosQuery = Depends(miembros_query),
                   lugares: CatalogoLugaresMapa = Depends(lugares_mapa)) -> ViajesService:
    from ...decisiones.http_api import decisiones_query
    from ...finanzas.http_api import finanzas_query_para, monedas_service
    from ...planificacion.http_api import planificacion_query
    from ...tiempo_real.http_api import revocacion_ubicaciones_para
    from ..infrastructure.saldos import SaldosLocales
    return ViajesService(SqlViajeRepositorio(s), mq,
                         SqlUnidadDeTrabajo(s), bus, config().max_miembros_por_viaje, SqlEnlaceInvitacionRepositorio(s), SaldosLocales(finanzas_query_para(s)), monedas_service(s),
                         revocacion_ubicaciones_para(s), lugares, planificacion_query(s).actividades_fuera_del_periodo,
                         decisiones_query(s).decision_confirmada)


async def miembro_actual(
    request: Request,
    viaje_id: str = Path(alias="viajeId"),
    u: UsuarioAutenticado = Depends(usuario_actual),
    mq: MiembrosQuery = Depends(miembros_query),
) -> MiembroContexto:
    """Resuelve el MiembroViaje del usuario a partir de {viajeId}. Sin membresía → 404."""
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        return await mq.contexto_para_escritura(viaje_id, u.id)
    return await mq.contexto(viaje_id, u.id)


async def organizador_actual(m: MiembroContexto = Depends(miembro_actual)) -> MiembroContexto:
    """El actor Organizador hereda de Integrante: estas rutas requieren el rol ORGANIZADOR."""
    if not m.es_organizador:
        raise prohibido("PERMISO_SOLO_ORGANIZADOR", "Solo el organizador del viaje puede hacer esto")
    return m


def miembros_query_para(s: AsyncSession) -> MiembrosQuery:
    """Para usar fuera de un request HTTP (por ejemplo, en el WebSocket)."""
    return MiembrosQuery(SqlViajeRepositorio(s), usuarios_query_para(s))
