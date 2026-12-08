from __future__ import annotations

import time
from collections import defaultdict

import bcrypt
from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..application.puertos import HasherPassword, RegistroIntentos, UsuarioRepositorio
from ..domain.usuario import Usuario
from .tablas import usuario


class SqlUsuarioRepositorio(UsuarioRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def actualizar_nombre(self, u: Usuario) -> None:
        await self.s.execute(update(usuario).where(usuario.c.id == u.id).values(nombre=u.nombre))
        await self.s.commit()

    @staticmethod
    def _dominio(r) -> Usuario:
        return Usuario(r.id, r.nombre, r.email, r.password_hash, r.email_verificado)

    async def guardar(self, u: Usuario) -> None:
        await self.s.execute(insert(usuario).values(id=u.id, nombre=u.nombre, email=u.email, password_hash=u.password_hash,
                                                    email_verificado=u.email_verificado))
        await self.s.commit()

    async def por_email(self, email: str) -> Usuario | None:
        r = (await self.s.execute(select(usuario).where(usuario.c.email == email))).first()
        return self._dominio(r) if r else None

    async def por_id(self, id: str) -> Usuario | None:
        r = (await self.s.execute(select(usuario).where(usuario.c.id == id))).first()
        return self._dominio(r) if r else None

    async def por_ids(self, ids: list[str]) -> list[Usuario]:
        if not ids:
            return []
        return [self._dominio(r) for r in (await self.s.execute(select(usuario).where(usuario.c.id.in_(ids)))).all()]


class BcryptHasher(HasherPassword):
    def hash(self, plano: str) -> str:
        return bcrypt.hashpw(plano.encode(), bcrypt.gensalt(rounds=10)).decode()

    def verificar(self, plano: str, hash: str) -> bool:
        return bcrypt.checkpw(plano.encode(), hash.encode())


class IntentosEnMemoria(RegistroIntentos):
    """Ventana deslizante en la memoria del proceso: alcanza para una instancia (el TP corre sin Redis).

    Con varias instancias cada una contaría por separado; ahí correspondería guardarlo en Redis.
    """

    def __init__(self, maximo: int = 5, ventana_s: int = 15 * 60, reloj=time.monotonic):
        self.maximo, self.ventana_s, self.reloj = maximo, ventana_s, reloj
        self.fallos: dict[str, list[float]] = defaultdict(list)

    def _vigentes(self, clave: str) -> list[float]:
        desde = self.reloj() - self.ventana_s
        self.fallos[clave] = [t for t in self.fallos[clave] if t > desde]
        return self.fallos[clave]

    def segundos_de_bloqueo(self, clave: str) -> int:
        vigentes = self._vigentes(clave)
        if len(vigentes) < self.maximo:
            return 0
        return max(1, int(vigentes[0] + self.ventana_s - self.reloj()))

    def fallo(self, clave: str) -> None:
        self._vigentes(clave).append(self.reloj())

    def exito(self, clave: str) -> None:
        self.fallos.pop(clave, None)
