"""Operaciones que necesitan los casos de uso; las implementa la capa externa."""

from abc import ABC, abstractmethod
from typing import Literal

TipoEventoViaje = Literal[
    "ubicacion.cambiada",
    "miembro.unido",
    "miembro.actualizado",
    "propuesta.cambiada",
    "comentario.creado",
    "encuesta.cambiada",
    "decision.cambiada",
    "itinerario.cambiado",
    "reserva.cambiada",
    "tarea.cambiada",
    "punto-encuentro.cambiado",
    "gasto.cambiado",
    "saldos.actualizados",
]


class UnidadDeTrabajo(ABC):
    @abstractmethod
    async def confirmar(self) -> None: ...


class PublicadorEventos(ABC):
    @abstractmethod
    async def publicar(self, tipo: TipoEventoViaje, viaje_id: str, id: str | None = None) -> None: ...
