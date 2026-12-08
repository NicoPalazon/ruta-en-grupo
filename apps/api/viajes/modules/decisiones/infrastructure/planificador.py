"""Adaptador local de Decisiones hacia la entrada pública de Planificación."""
from ...planificacion.public_api import ActividadesDesdeResultados
from ..application.puertos import PlanificadorActividades


class PlanificadorLocal(PlanificadorActividades):
    def __init__(self, entrada: ActividadesDesdeResultados):
        self.entrada = entrada

    async def incorporar(self, viaje_id: str, decision_id: str, propuesta: dict) -> None:
        await self.entrada.incorporar(viaje_id, decision_id, propuesta)

    async def retirar(self, viaje_id: str, decision_id: str) -> None:
        await self.entrada.retirar(viaje_id, decision_id)
