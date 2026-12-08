from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import EmailStr, Field, StringConstraints, field_validator

from ....shared.infrastructure.config import config
from ....shared.interface.http import Entrada, Salida, problema
from ..application.auth import AuthService, UsuarioAutenticado
from ..application.sesiones import VIGENCIA_ABSOLUTA, VIGENCIA_DISPOSITIVO, VIGENCIA_INTENTO, Acceso, SesionesService
from .deps import auth_service, cookie_intento, cookie_recordar, cookie_sesion, sesiones_service, usuario_actual

router = APIRouter(prefix="/auth", tags=["identidad"])


# Las contraseñas se usan tal cual: `Entrada` recorta espacios en los textos, acá no (API-08).
Password = Annotated[str, StringConstraints(strip_whitespace=False)]


class Registro(Entrada):
    nombre: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: Password = Field(min_length=8)
    recordar: bool = False

    @field_validator("password")
    @classmethod
    def _bcrypt_72_bytes(cls, valor: str) -> str:
        # bcrypt solo usa los primeros 72 bytes: más largo daría una falsa sensación de seguridad.
        if len(valor.encode("utf-8")) > 72:
            raise ValueError("La contraseña puede tener hasta 72 bytes (unos 72 caracteres sin tildes ni emojis)")
        return valor


class Login(Entrada):
    email: EmailStr
    password: Password = Field(min_length=1, max_length=4096)
    recordar: bool = False


class Perfil(Entrada):
    nombre: str = Field(min_length=1, max_length=100)


class UsuarioSalida(Salida):
    id: str
    nombre: str
    email: str
    email_verificado: bool
    """Si es falso, las invitaciones individuales quedan ocultas hasta abrir el enlace del correo (API-06)."""


class SesionSalida(Salida):
    """El token NO viaja en el cuerpo: va en la cookie httpOnly (ADR 0017)."""

    usuario: UsuarioSalida


class EstadoSesion(Salida):
    sesion: Literal["activa", "inactiva", "reemplazada"]
    dispositivo_recordado: bool


class Salir(Entrada):
    olvidar: bool = False


def _guardar(response: Response, nombre: str, token: str, segundos: int, path: str = "/", samesite="lax"):
    response.set_cookie(nombre, token, max_age=segundos, path=path, httponly=True,
                        secure=config().cookie_segura, samesite=samesite)


def _borrar(response: Response, nombre: str, path: str = "/", samesite="lax"):
    response.delete_cookie(nombre, path=path, httponly=True, secure=config().cookie_segura, samesite=samesite)


AUTH_PATH = "/api/v1/auth"


def _acceso(response: Response, resultado: Acceso):
    if resultado.intento:
        response = problema(409, "Ya tenés una sesión activa en otro dispositivo", "SESSION_ACTIVE_ELSEWHERE")
        _guardar(response, cookie_intento(), resultado.intento, int(VIGENCIA_INTENTO.total_seconds()), AUTH_PATH, "strict")
        response.headers["Cache-Control"] = "no-store"
        return response
    assert resultado.sesion and resultado.usuario
    _guardar(response, cookie_sesion(), resultado.sesion, int(VIGENCIA_ABSOLUTA.total_seconds()))
    _borrar(response, cookie_intento(), AUTH_PATH, "strict")
    if resultado.recordar:
        _guardar(response, cookie_recordar(), resultado.recordar, int(VIGENCIA_DISPOSITIVO.total_seconds()), AUTH_PATH, "strict")
    else:
        _borrar(response, cookie_recordar(), AUTH_PATH, "strict")
    response.headers["Cache-Control"] = "no-store"
    return {"usuario": AuthService.vista(resultado.usuario)}


@router.post("/registro", status_code=201, response_model=SesionSalida, summary="Crear una cuenta (abre la sesión)")
async def registrar(b: Registro, response: Response, s: AuthService = Depends(auth_service),
                    sesiones: SesionesService = Depends(sesiones_service)):
    u = await s.registrar(b.nombre, b.email, b.password)
    return _acceso(response, await sesiones.iniciar(u.id, None, b.recordar, None))


@router.post("/login", response_model=SesionSalida, summary="Iniciar sesión")
async def login(b: Login, request: Request, response: Response, s: AuthService = Depends(auth_service),
                sesiones: SesionesService = Depends(sesiones_service)):
    u = await s.login(b.email, b.password)
    return _acceso(response, await sesiones.iniciar(u.id, request.cookies.get(cookie_sesion()), b.recordar,
                                                  request.cookies.get(cookie_recordar())))


@router.post("/activar", response_model=SesionSalida, summary="Reactivar con el dispositivo recordado")
async def activar(request: Request, response: Response, sesiones: SesionesService = Depends(sesiones_service)):
    return _acceso(response, await sesiones.recuperar(request.cookies.get(cookie_recordar()),
                                                    request.cookies.get(cookie_sesion())))


@router.post("/confirmar-cambio", response_model=SesionSalida, summary="Confirmar el reemplazo de la sesión")
async def confirmar(request: Request, response: Response, sesiones: SesionesService = Depends(sesiones_service)):
    return _acceso(response, await sesiones.confirmar(request.cookies.get(cookie_intento()),
                                                    request.cookies.get(cookie_recordar())))


@router.post("/cancelar-cambio", status_code=204, summary="Cancelar el intento de reemplazo")
async def cancelar(request: Request, response: Response, sesiones: SesionesService = Depends(sesiones_service)):
    await sesiones.cancelar(request.cookies.get(cookie_intento()))
    _borrar(response, cookie_intento(), AUTH_PATH, "strict")


@router.get("/estado", response_model=EstadoSesion, summary="Estado de sesión y recuperación")
async def estado(request: Request, response: Response, sesiones: SesionesService = Depends(sesiones_service)):
    response.headers["Cache-Control"] = "no-store"
    return await sesiones.estado(request.cookies.get(cookie_sesion()), request.cookies.get(cookie_recordar()))


@router.post("/salir", status_code=204, summary="Revocar la sesión y opcionalmente olvidar el dispositivo")
async def salir(request: Request, response: Response, b: Salir | None = None,
                sesiones: SesionesService = Depends(sesiones_service)):
    olvidar = bool(b and b.olvidar)
    await sesiones.salir(request.cookies.get(cookie_sesion()), request.cookies.get(cookie_recordar()), olvidar)
    await sesiones.cancelar(request.cookies.get(cookie_intento()))
    _borrar(response, cookie_sesion())
    _borrar(response, cookie_intento(), AUTH_PATH, "strict")
    if olvidar:
        _borrar(response, cookie_recordar(), AUTH_PATH, "strict")


@router.get("/yo", response_model=UsuarioSalida, summary="Usuario de la sesión")
async def yo(u: UsuarioAutenticado = Depends(usuario_actual), s: AuthService = Depends(auth_service)):
    return await s.yo(u.id)


@router.put("/yo", response_model=SesionSalida, summary="Actualizar mi nombre")
async def actualizar_perfil(b: Perfil, u: UsuarioAutenticado = Depends(usuario_actual),
                            s: AuthService = Depends(auth_service)):
    return {"usuario": await s.actualizar_perfil(u.id, b.nombre)}
