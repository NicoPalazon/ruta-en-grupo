from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ....shared.domain.errores import conflicto, demasiados_intentos, no_autenticado
from ..domain.usuario import Usuario, normalizar_email
from .puertos import HasherPassword, RegistroIntentos, UsuarioRepositorio


@dataclass(frozen=True)
class UsuarioAutenticado:
    id: str
    nombre: str
    email: str
    vence: datetime | None = None
    sesion_id: str | None = None


class AuthService:
    def __init__(self, usuarios: UsuarioRepositorio, hasher: HasherPassword,
                 intentos: RegistroIntentos | None = None, hash_ficticio: str | None = None):
        self.usuarios, self.hasher = usuarios, hasher
        self.intentos, self.hash_ficticio = intentos, hash_ficticio

    async def registrar(self, nombre: str, email: str, password: str) -> Usuario:
        if await self.usuarios.por_email(normalizar_email(email)):
            raise conflicto("IDENTIDAD_EMAIL_EN_USO", "Ya existe una cuenta con ese email")
        u = Usuario.registrar(nombre, email, self.hasher.hash(password))
        await self.usuarios.guardar(u)
        return u

    async def login(self, email: str, password: str) -> Usuario:
        """API-08: límite de intentos por email y mismo costo de cómputo exista o no la cuenta."""
        clave = normalizar_email(email)
        if self.intentos and (espera := self.intentos.segundos_de_bloqueo(clave)):
            raise demasiados_intentos("IDENTIDAD_DEMASIADOS_INTENTOS", "Demasiados intentos. Probá de nuevo en unos minutos",
                                      reintentarEnSegundos=espera)
        u = await self.usuarios.por_email(clave)
        if len(password.encode()) > 72:
            ok = False
        elif u is None:
            # Se verifica igual contra un hash ficticio: la respuesta tarda lo mismo que con una cuenta real.
            if self.hash_ficticio:
                self.hasher.verificar(password, self.hash_ficticio)
            ok = False
        else:
            ok = self.hasher.verificar(password, u.password_hash)
            # Compatibilidad: antes de API-08 la contraseña se guardaba sin espacios al borde.
            if not ok and password != password.strip():
                ok = self.hasher.verificar(password.strip(), u.password_hash)
        if not ok:
            if self.intentos:
                self.intentos.fallo(clave)
            raise no_autenticado("IDENTIDAD_CREDENCIALES_INVALIDAS", "Email o contraseña incorrectos")
        if self.intentos:
            self.intentos.exito(clave)
        return u

    async def yo(self, id: str) -> dict:
        u = await self.usuarios.por_id(id)
        if not u:
            raise no_autenticado("IDENTIDAD_SESION_INVALIDA", "Sesión inválida")
        return self.vista(u)

    async def actualizar_perfil(self, id: str, nombre: str) -> dict:
        u = await self.usuarios.por_id(id)
        if not u:
            raise no_autenticado("IDENTIDAD_SESION_INVALIDA", "Sesión inválida")
        u.cambiar_nombre(nombre)
        await self.usuarios.actualizar_nombre(u)
        return self.vista(u)

    @staticmethod
    def vista(u: Usuario) -> dict:
        return {"id": u.id, "nombre": u.nombre, "email": u.email, "emailVerificado": u.email_verificado}


class UsuariosQuery:
    """Consulta expuesta a otros módulos (Núcleo la usa para nombres y emails)."""

    def __init__(self, usuarios: UsuarioRepositorio):
        self.usuarios = usuarios

    async def resumen(self, ids: list[str]) -> dict[str, dict[str, str]]:
        us = await self.usuarios.por_ids(list(set(ids)))
        return {u.id: {"nombre": u.nombre, "email": u.email} for u in us}
