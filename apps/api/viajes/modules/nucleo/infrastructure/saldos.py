from ...finanzas.public_api import FinanzasQuery
from ..application.puertos import SaldosDelViaje


class SaldosLocales(SaldosDelViaje):
    def __init__(self, consulta: FinanzasQuery):
        self.consulta = consulta

    async def esta_saldado(self, viaje_id: str) -> bool:
        return await self.consulta.esta_saldado(viaje_id)

    async def saldo_de(self, viaje_id: str, miembro_id: str) -> int:
        return await self.consulta.saldo_de(viaje_id, miembro_id)
