"""Entrada pública de configuración del viaje, sin confirmar la transacción ajena."""
from abc import ABC, abstractmethod

from ....shared.domain.errores import no_encontrado
from .miembros import MiembroContexto
from .puertos import ViajeRepositorio


class ConfiguracionDelViaje(ABC):
    @abstractmethod
    async def simplificacion(self, viaje_id: str) -> bool: ...

    @abstractmethod
    async def cambiar_simplificacion(self, ctx: MiembroContexto, habilitada: bool) -> None: ...


class ConfiguracionViajeService(ConfiguracionDelViaje):
    def __init__(self, viajes: ViajeRepositorio):
        self.viajes = viajes

    async def simplificacion(self, viaje_id: str) -> bool:
        viaje = await self.viajes.por_id(viaje_id)
        if not viaje:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        return viaje.simplificacion_deudas

    async def cambiar_simplificacion(self, ctx: MiembroContexto, habilitada: bool) -> None:
        viaje = await self.viajes.para_actualizar(ctx.viaje_id)
        if not viaje:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        viaje.configurar_simplificacion(ctx.miembro_id, habilitada)
        await self.viajes.guardar(viaje)
