from __future__ import annotations

from abc import ABC, abstractmethod

from ..domain.itinerario import Itinerario
from ..domain.organizacion import ParticipacionActividad, PuntoEncuentro, Reserva, Tarea


class ItinerarioRepositorio(ABC):
    @abstractmethod
    async def cargar(self, viaje_id: str, desde: str | None, hasta: str | None) -> Itinerario: ...
    @abstractmethod
    async def guardar(self, it: Itinerario) -> None: ...


class ParticipacionRepositorio(ABC):
    @abstractmethod
    async def guardar(self, p: ParticipacionActividad) -> None: ...
    @abstractmethod
    async def obtener(self, actividad_id: str, miembro_id: str) -> ParticipacionActividad | None: ...
    @abstractmethod
    async def de_actividades(self, ids: list[str]) -> list[ParticipacionActividad]: ...


class ReservaRepositorio(ABC):
    @abstractmethod
    async def guardar(self, r: Reserva) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Reserva | None: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[Reserva]: ...


class TareaRepositorio(ABC):
    @abstractmethod
    async def guardar(self, t: Tarea) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> Tarea | None: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[Tarea]: ...


class PuntoEncuentroRepositorio(ABC):
    @abstractmethod
    async def por_actividad(self, viaje_id: str, actividad_id: str) -> PuntoEncuentro | None: ...
    @abstractmethod
    async def guardar(self, p: PuntoEncuentro) -> None: ...
    @abstractmethod
    async def por_id(self, viaje_id: str, id: str) -> PuntoEncuentro | None: ...
    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[PuntoEncuentro]: ...
