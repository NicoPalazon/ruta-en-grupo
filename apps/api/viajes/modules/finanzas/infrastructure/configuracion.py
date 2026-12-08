"""Adaptador local: Finanzas no conoce la tabla Viaje."""
from ...nucleo.public_api import ConfiguracionDelViaje, MiembroContexto
from ..application.puertos import ConfiguracionFinancieraDelViaje


class ConfiguracionViajeLocal(ConfiguracionFinancieraDelViaje):
    def __init__(self, configuracion: ConfiguracionDelViaje):
        self.configuracion = configuracion

    async def habilitada(self, viaje_id: str) -> bool:
        return await self.configuracion.simplificacion(viaje_id)

    async def guardar(self, ctx: MiembroContexto, habilitada: bool) -> None:
        await self.configuracion.cambiar_simplificacion(ctx, habilitada)
