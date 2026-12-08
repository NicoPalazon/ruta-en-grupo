from __future__ import annotations

from abc import ABC, abstractmethod

from ..domain.usuario import Usuario


class UsuarioRepositorio(ABC):
    @abstractmethod
    async def actualizar_nombre(self, u: Usuario) -> None: ...
    @abstractmethod
    async def guardar(self, u: Usuario) -> None: ...
    @abstractmethod
    async def por_email(self, email: str) -> Usuario | None: ...
    @abstractmethod
    async def por_id(self, id: str) -> Usuario | None: ...
    @abstractmethod
    async def por_ids(self, ids: list[str]) -> list[Usuario]: ...


class HasherPassword(ABC):
    @abstractmethod
    def hash(self, plano: str) -> str: ...
    @abstractmethod
    def verificar(self, plano: str, hash: str) -> bool: ...


class RegistroIntentos(ABC):
    """Intentos fallidos de login por clave (email normalizado). API-08."""

    @abstractmethod
    def segundos_de_bloqueo(self, clave: str) -> int:
        """0 si puede intentar; si no, cuántos segundos faltan."""
    @abstractmethod
    def fallo(self, clave: str) -> None: ...
    @abstractmethod
    def exito(self, clave: str) -> None: ...
