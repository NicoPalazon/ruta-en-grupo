"""Casos de uso de sesión única. La exclusión por usuario dura hasta el commit."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Protocol

from ....shared.application.puertos import UnidadDeTrabajo
from ....shared.domain.errores import DomainError, conflicto, no_autenticado
from ....shared.domain.ids import uuid7
from ....shared.domain.reloj import ahora
from ..domain.usuario import Usuario
from .auth import UsuarioAutenticado

VIGENCIA_ABSOLUTA = timedelta(hours=12)
INACTIVIDAD = timedelta(minutes=30)
VIGENCIA_DISPOSITIVO = timedelta(days=30)
VIGENCIA_INTENTO = timedelta(minutes=5)


def digest(token: str | None) -> str:
    return sha256(token.encode()).hexdigest() if token and len(token) <= 128 else ""


@dataclass(frozen=True)
class Sesion:
    id: str
    usuario_id: str
    dispositivo_id: str | None
    vence_inactividad_en: datetime
    vence_absoluto_en: datetime
    revocada_en: datetime | None = None
    reemplazada_por: str | None = None

    @property
    def vence(self) -> datetime:
        return min(self.vence_inactividad_en, self.vence_absoluto_en)

    def vigente(self, instante: datetime) -> bool:
        return self.revocada_en is None and instante < self.vence


@dataclass(frozen=True)
class Dispositivo:
    id: str
    usuario_id: str


@dataclass(frozen=True)
class Intento:
    id: str
    usuario_id: str
    sesion_previa_id: str
    dispositivo_id: str | None
    dispositivo_hash: str | None
    recordar: bool


@dataclass(frozen=True)
class Acceso:
    usuario: Usuario | None = None
    sesion: str | None = None
    recordar: str | None = None
    intento: str | None = None


class SesionesRepositorio(Protocol):
    async def bloquear_usuario(self, usuario_id: str) -> Usuario | None: ...
    async def activa(self, usuario_id: str) -> Sesion | None: ...
    async def con_token(self, token_hash: str) -> tuple[Sesion, Usuario] | None: ...
    async def registrar_sesion(self, sesion: Sesion, token_hash: str, instante: datetime) -> None: ...
    async def vincular_dispositivo(self, id: str, dispositivo_id: str) -> None: ...
    async def actividad(self, id: str, instante: datetime, vence: datetime) -> bool: ...
    async def revocar(self, id: str, instante: datetime, reemplazo: str | None) -> None: ...
    async def dispositivo(self, token_hash: str, instante: datetime) -> Dispositivo | None: ...
    async def guardar_dispositivo(self, dispositivo: Dispositivo, token_hash: str, instante: datetime) -> None: ...
    async def revocar_dispositivo(self, id: str, instante: datetime) -> None: ...
    async def intento(self, token_hash: str, instante: datetime) -> Intento | None: ...
    async def guardar_intento(self, intento: Intento, token_hash: str, instante: datetime) -> None: ...
    async def consumir_intento(self, token_hash: str) -> bool: ...


class CambiosDeSesion(Protocol):
    def pausar(self, id: str) -> None: ...
    def reanudar(self, id: str) -> None: ...
    def cerrar(self, id: str, reemplazada: bool) -> None: ...
    def renovar(self, id: str, vence: datetime) -> None: ...


class SesionesService:
    def __init__(self, repo: SesionesRepositorio, uow: UnidadDeTrabajo, cambios: CambiosDeSesion):
        self.repo, self.uow, self.cambios = repo, uow, cambios

    async def iniciar(self, usuario_id: str, actual: str | None, recordar: bool,
                      credencial: str | None, *, recuperar: bool = False) -> Acceso:
        usuario = await self.repo.bloquear_usuario(usuario_id)
        if not usuario:
            raise no_autenticado("IDENTIDAD_SIN_SESION", "Necesitás iniciar sesión")
        instante = ahora()
        dispositivo_hash = digest(credencial)
        dispositivo = await self.repo.dispositivo(dispositivo_hash, instante)
        if dispositivo and dispositivo.usuario_id != usuario.id:
            dispositivo = None
        if recuperar and not dispositivo:
            raise no_autenticado("IDENTIDAD_DISPOSITIVO_INVALIDO", "El dispositivo recordado ya no es válido")
        previa = await self.repo.activa(usuario.id)
        anterior = await self.repo.con_token(digest(actual))
        recordar = recordar or recuperar or dispositivo is not None
        if previa and previa.vigente(instante):
            if anterior and anterior[0].id == previa.id:
                nuevo_token, dispositivo_id = await self._recordar(usuario.id, dispositivo, recordar, instante)
                if dispositivo_id and dispositivo_id != previa.dispositivo_id:
                    await self.repo.vincular_dispositivo(previa.id, dispositivo_id)
                # El navegador que ya tiene la sesión conserva el mismo secreto.
                await self.uow.confirmar()
                return Acceso(usuario, actual, nuevo_token)
            prueba = token_urlsafe(32)
            intento = Intento(uuid7(), usuario.id, previa.id, dispositivo.id if dispositivo else None,
                              dispositivo_hash if dispositivo else None, recordar)
            await self.repo.guardar_intento(intento, digest(prueba), instante)
            await self.uow.confirmar()
            return Acceso(intento=prueba)
        return await self._abrir(usuario, previa, dispositivo, recordar, instante)

    async def recuperar(self, credencial: str | None, actual: str | None) -> Acceso:
        dispositivo = await self.repo.dispositivo(digest(credencial), ahora())
        if not dispositivo:
            raise no_autenticado("IDENTIDAD_DISPOSITIVO_INVALIDO", "El dispositivo recordado ya no es válido")
        return await self.iniciar(dispositivo.usuario_id, actual, True, credencial, recuperar=True)

    async def confirmar(self, prueba: str | None, credencial: str | None) -> Acceso:
        prueba_hash = digest(prueba)
        intento = await self.repo.intento(prueba_hash, ahora())
        usuario = await self.repo.bloquear_usuario(intento.usuario_id) if intento else None
        instante = ahora()
        if not intento or not usuario or not await self.repo.intento(prueba_hash, instante):
            raise no_autenticado("IDENTIDAD_INTENTO_INVALIDO", "La confirmación venció. Volvé a iniciar el acceso")
        previa = await self.repo.activa(usuario.id)
        dispositivo = None
        if intento.dispositivo_id:
            if digest(credencial) == intento.dispositivo_hash:
                dispositivo = await self.repo.dispositivo(digest(credencial), instante)
            if not dispositivo or dispositivo.id != intento.dispositivo_id:
                raise no_autenticado("IDENTIDAD_DISPOSITIVO_INVALIDO", "El dispositivo recordado ya no es válido")
        if not await self.repo.consumir_intento(prueba_hash):
            raise no_autenticado("IDENTIDAD_INTENTO_INVALIDO", "La confirmación ya se usó")
        if previa and previa.id != intento.sesion_previa_id:
            await self.uow.confirmar()
            raise conflicto("IDENTIDAD_INTENTO_SUPERADO", "La sesión cambió. Volvé a iniciar el acceso")
        return await self._abrir(usuario, previa, dispositivo, intento.recordar, instante)

    async def cancelar(self, prueba: str | None) -> None:
        await self.repo.consumir_intento(digest(prueba))
        await self.uow.confirmar()

    async def _recordar(self, usuario_id: str, dispositivo: Dispositivo | None, recordar: bool,
                        instante: datetime) -> tuple[str | None, str | None]:
        if not recordar:
            return None, None
        dispositivo = dispositivo or Dispositivo(uuid7(), usuario_id)
        token = token_urlsafe(32)
        await self.repo.guardar_dispositivo(dispositivo, digest(token), instante)
        return token, dispositivo.id

    async def _abrir(self, usuario: Usuario, previa: Sesion | None, dispositivo: Dispositivo | None,
                    recordar: bool, instante: datetime) -> Acceso:
        token, id = token_urlsafe(32), uuid7()
        recordado, dispositivo_id = await self._recordar(usuario.id, dispositivo, recordar, instante)
        if previa:
            await self.repo.revocar(previa.id, instante, id if previa.vigente(instante) else None)
        nueva = Sesion(id, usuario.id, dispositivo_id, instante + INACTIVIDAD, instante + VIGENCIA_ABSOLUTA)
        await self.repo.registrar_sesion(nueva, digest(token), instante)
        await self._confirmar_cierre(previa.id if previa else None, reemplazada=bool(previa and previa.vigente(instante)))
        return Acceso(usuario, token, recordado)

    async def _confirmar_cierre(self, id: str | None, *, reemplazada: bool) -> None:
        if id:
            self.cambios.pausar(id)
        try:
            await self.uow.confirmar()
            if id:
                self.cambios.cerrar(id, reemplazada)
        finally:
            if id:
                self.cambios.reanudar(id)

    async def autenticar(self, token: str | None, *, actividad: bool = False) -> UsuarioAutenticado:
        fila = await self.repo.con_token(digest(token))
        instante = ahora()
        if not fila:
            raise no_autenticado("IDENTIDAD_SIN_SESION", "Necesitás iniciar sesión")
        sesion, usuario = fila
        if sesion.reemplazada_por:
            raise no_autenticado("SESSION_REPLACED", "Tu sesión se abrió en otro dispositivo")
        if not sesion.vigente(instante):
            raise no_autenticado("IDENTIDAD_SESION_VENCIDA", "Tu sesión terminó")
        vence = sesion.vence
        if actividad and sesion.vence_inactividad_en <= instante + INACTIVIDAD - timedelta(minutes=1):
            if not await self.repo.actividad(sesion.id, instante, instante + INACTIVIDAD):
                return await self.autenticar(token)
            await self.uow.confirmar()
            vence = min(instante + INACTIVIDAD, sesion.vence_absoluto_en)
            self.cambios.renovar(sesion.id, vence)
        return UsuarioAutenticado(usuario.id, usuario.nombre, usuario.email, vence, sesion.id)

    async def salir(self, token: str | None, credencial: str | None, olvidar: bool) -> None:
        fila = await self.repo.con_token(digest(token))
        dispositivo = await self.repo.dispositivo(digest(credencial), ahora()) if olvidar else None
        usuarios = {dispositivo.usuario_id} if dispositivo else set()
        if fila:
            usuarios.add(fila[0].usuario_id)
        for usuario_id in sorted(usuarios):
            await self.repo.bloquear_usuario(usuario_id)
        fila = await self.repo.con_token(digest(token))
        if dispositivo:
            vigente = await self.repo.dispositivo(digest(credencial), ahora())
            if vigente:
                await self.repo.revocar_dispositivo(vigente.id, ahora())
        if fila and fila[0].revocada_en is None:
            await self.repo.revocar(fila[0].id, ahora(), None)
            await self._confirmar_cierre(fila[0].id, reemplazada=False)
        else:
            await self.uow.confirmar()

    async def estado(self, token: str | None, credencial: str | None) -> dict:
        try:
            await self.autenticar(token)
            sesion = "activa"
        except DomainError as e:
            sesion = "reemplazada" if e.code == "SESSION_REPLACED" else "inactiva"
        return {"sesion": sesion, "dispositivoRecordado": bool(await self.repo.dispositivo(digest(credencial), ahora()))}
