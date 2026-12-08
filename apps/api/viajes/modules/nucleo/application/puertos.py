from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol

from ..domain.enlace_invitacion import EnlaceInvitacion
from ..domain.viaje import Viaje


class ViajeRepositorio(ABC):
    @abstractmethod
    async def para_actualizar(self, id: str) -> Viaje | None:
        """Obtiene el viaje con exclusión de otras altas/gestiones hasta terminar la unidad de trabajo."""
        ...
    @abstractmethod
    async def guardar(self, v: Viaje) -> None: ...
    @abstractmethod
    async def por_id(self, id: str) -> Viaje | None: ...
    @abstractmethod
    async def de_usuario(self, usuario_id: str) -> list[Viaje]: ...


class CatalogoLugaresMapa(ABC):
    @abstractmethod
    async def por_id(self, id: int) -> dict | None: ...
    @abstractmethod
    async def buscar(self, texto: str) -> list[dict]: ...


class EnlaceInvitacionRepositorio(ABC):
    @abstractmethod
    async def guardar(self, enlace: EnlaceInvitacion) -> None: ...
    @abstractmethod
    async def por_viaje(self, viaje_id: str) -> EnlaceInvitacion | None: ...
    @abstractmethod
    async def por_token(self, token: str) -> EnlaceInvitacion | None: ...


class SaldosDelViaje(ABC):
    @abstractmethod
    async def esta_saldado(self, viaje_id: str) -> bool: ...

    @abstractmethod
    async def saldo_de(self, viaje_id: str, miembro_id: str) -> int: ...


class RevocacionUbicaciones(Protocol):
    async def eliminar(self, viaje_id: str, miembro_id: str | None) -> None: ...
    def pausar(self, viaje_id: str) -> None: ...
    def reanudar(self, viaje_id: str) -> None: ...
    def revocar(self, viaje_id: str, miembro_id: str | None, generacion: int, retiro: bool) -> None: ...
