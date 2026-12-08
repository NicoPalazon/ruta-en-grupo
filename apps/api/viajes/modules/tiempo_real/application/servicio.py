"""CU3: verificar permisos del viaje y coordinar lecturas y escrituras de ubicación."""

from collections.abc import Callable
from datetime import datetime, timedelta

from ....shared.domain.errores import DomainError, invalido
from ....shared.domain.reloj import ahora
from ...nucleo.public_api import MiembrosQuery
from ..domain.posicion import PosicionCompartida
from .puertos import PosicionStore


class TiempoRealService:
    def __init__(self, store: PosicionStore, miembros: MiembrosQuery):
        self.store, self.miembros = store, miembros

    async def observador(self, viaje_id: str, usuario_id: str) -> str:
        return await self.miembros.receptor_ubicaciones(viaje_id, usuario_id)

    async def snapshot(self, viaje_id: str, usuario_id: str) -> list[dict]:
        _, generaciones = await self.miembros.generacion_ubicaciones(viaje_id, usuario_id)
        return await self.store.listar(viaje_id, generaciones)

    async def autorizar_reporte(self, viaje_id: str, usuario_id: str, captura: datetime) -> tuple[str, int, datetime]:
        miembro, generacion = await self.miembros.publicacion_ubicacion(viaje_id, usuario_id)
        recibida = ahora()
        if not recibida - timedelta(seconds=60) <= captura <= recibida + timedelta(seconds=15):
            raise invalido("TIEMPO_REAL_CAPTURA_INVALIDA", "La lectura GPS está fuera de la ventana permitida")
        return miembro, generacion, recibida

    async def persistir(self, p: PosicionCompartida, vigente: Callable[[], bool]) -> None:
        # El lock de la fila del viaje serializa esta escritura con bajas, salidas y archivo.
        try:
            identidad = await self.miembros.publicacion_ubicacion(p.viaje_id, p.usuario_id, bloquear=True)
        except DomainError:
            return
        if vigente() and identidad == (p.miembro_id, p.consentimiento_generacion):
            await self.store.guardar(p)
