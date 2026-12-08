from ...planificacion.public_api import UbicacionesDelViaje
from ..application.puertos import UbicacionesDePropuestas


class UbicacionesLocales(UbicacionesDePropuestas):
    def __init__(self, entrada: UbicacionesDelViaje):
        self.entrada = entrada

    async def resolver(self, viaje_id: str, entrada: dict | None) -> str | None:
        return await self.entrada.resolver(viaje_id, entrada)

    async def por_ids(self, viaje_id: str, ids: list[str]) -> dict[str, dict]:
        return await self.entrada.por_ids(viaje_id, ids)
