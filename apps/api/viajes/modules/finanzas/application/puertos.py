from __future__ import annotations

from abc import ABC, abstractmethod

from ...nucleo.public_api import MiembroContexto
from ..domain.gasto import Gasto, Liquidacion


class GastoRepositorio(ABC):
    @abstractmethod
    async def guardar(self, g: Gasto) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Gasto | None: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[Gasto]: ...

    @abstractmethod
    async def pagina(self, viaje_id: str, miembro_id: str | None, texto: str, categoria: str | None,
                     desde: str | None, hasta: str | None, limite: int, desplazamiento: int) -> tuple[list[Gasto], int]: ...


class LiquidacionRepositorio(ABC):
    @abstractmethod
    async def guardar(self, l: Liquidacion) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Liquidacion | None: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[Liquidacion]: ...


class ConfiguracionFinancieraDelViaje(ABC):
    """Colaboración con el dueño del viaje; los saldos siguen siendo derivados."""
    @abstractmethod
    async def habilitada(self, viaje_id: str) -> bool: ...
    @abstractmethod
    async def guardar(self, ctx: MiembroContexto, habilitada: bool) -> None: ...
