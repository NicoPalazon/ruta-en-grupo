"""Composición y lectura de sesión para los transportes HTTP y WebSocket."""

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.infrastructure.config import config
from ....shared.infrastructure.db import fabrica_sesiones, sesion
from ....shared.infrastructure.uow import SqlUnidadDeTrabajo
from ..application.auth import AuthService, UsuarioAutenticado, UsuariosQuery
from ..application.sesiones import SesionesService
from ..infrastructure.adaptadores import BcryptHasher, IntentosEnMemoria, SqlUsuarioRepositorio
from ..infrastructure.sesiones import SqlSesionesRepositorio

_intentos = IntentosEnMemoria()
_hash_ficticio = BcryptHasher().hash("cuenta-inexistente")


def auth_service(s: AsyncSession = Depends(sesion)) -> AuthService:
    return AuthService(SqlUsuarioRepositorio(s), BcryptHasher(), _intentos, _hash_ficticio)


def sesiones_service(s: AsyncSession = Depends(sesion)) -> SesionesService:
    from ...tiempo_real.http_api import cambios_de_sesion

    return SesionesService(SqlSesionesRepositorio(s), SqlUnidadDeTrabajo(s), cambios_de_sesion)


def usuarios_query(s: AsyncSession = Depends(sesion)) -> UsuariosQuery:
    return usuarios_query_para(s)


def usuarios_query_para(s: AsyncSession) -> UsuariosQuery:
    return UsuariosQuery(SqlUsuarioRepositorio(s))


def cookie_sesion() -> str:
    return "__Host-sesion" if config().cookie_segura else "sesion"


def cookie_recordar() -> str:
    return "__Secure-recordar" if config().cookie_segura else "recordar"


def cookie_intento() -> str:
    return "__Secure-activar" if config().cookie_segura else "activar"


async def verificar_sesion(token: str | None, *, actividad: bool = False) -> UsuarioAutenticado:
    async with fabrica_sesiones()() as s:
        return await sesiones_service(s).autenticar(token, actividad=actividad)


async def usuario_actual(request: Request) -> UsuarioAutenticado:
    return await verificar_sesion(request.cookies.get(cookie_sesion()), actividad=True)
