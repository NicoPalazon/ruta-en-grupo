"""Entrada pública de lectura; no usa servicios ni datos de otros módulos."""
from ..domain.dinero import Parte, calcular_saldos
from .puertos import GastoRepositorio, LiquidacionRepositorio


class FinanzasQuery:
    def __init__(self, gastos: GastoRepositorio, liquidaciones: LiquidacionRepositorio):
        self.gastos, self.liquidaciones = gastos, liquidaciones

    async def _saldos(self, viaje_id: str) -> dict[str, int]:
        gs = await self.gastos.de_viaje(viaje_id)
        ls = [l for l in await self.liquidaciones.de_viaje(viaje_id) if l.vigente]
        saldos = calcular_saldos([], [Parte(a.miembro_id, a.monto_pagado) for g in gs for a in g.aportes],
                                [Parte(p.miembro_id, p.monto_asignado) for g in gs for p in g.partes],
                                [(l.deudor_id, l.acreedor_id, l.monto) for l in ls])
        return saldos

    async def esta_saldado(self, viaje_id: str) -> bool:
        return all(s == 0 for s in (await self._saldos(viaje_id)).values())

    async def saldo_de(self, viaje_id: str, miembro_id: str) -> int:
        return (await self._saldos(viaje_id)).get(miembro_id, 0)
