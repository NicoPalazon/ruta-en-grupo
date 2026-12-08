from __future__ import annotations

from abc import ABC, abstractmethod

from ..domain.comentario import Comentario
from ..domain.decision import Decision
from ..domain.encuesta import Encuesta
from ..domain.propuesta import Propuesta


class PropuestaRepositorio(ABC):
    @abstractmethod
    async def guardar(self, p: Propuesta) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Propuesta | None: ...
    @abstractmethod
    async def por_ids(self, viaje_id: str, ids: list[str]) -> list[Propuesta]: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[Propuesta]: ...


class UbicacionesDePropuestas(ABC):
    @abstractmethod
    async def resolver(self, viaje_id: str, entrada: dict | None) -> str | None: ...

    @abstractmethod
    async def por_ids(self, viaje_id: str, ids: list[str]) -> dict[str, dict]: ...


class EncuestaRepositorio(ABC):
    @abstractmethod
    async def para_actualizar(self, viaje_id: str, id: str) -> Encuesta | None: ...
    @abstractmethod
    async def guardar(self, e: Encuesta) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Encuesta | None: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[Encuesta]: ...


class DecisionRepositorio(ABC):
    @abstractmethod
    async def guardar(self, d: Decision) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Decision | None: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[Decision]: ...


class ComentarioRepositorio(ABC):
    @abstractmethod
    async def guardar(self, c: Comentario) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Comentario | None: ...
    @abstractmethod
    async def de_objetivo(self, viaje_id: str, tipo: str, objetivo_id: str) -> list[Comentario]: ...


class PlanificadorActividades(ABC):
    """Cambios preparados en la transacción del caso de uso llamador; no confirma."""

    @abstractmethod
    async def incorporar(self, viaje_id: str, decision_id: str, propuesta: dict) -> None: ...

    @abstractmethod
    async def retirar(self, viaje_id: str, decision_id: str) -> None: ...
