"""Ciclo de vida del hub y buzón de persistencia independiente de la red."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.domain.reloj import ahora
from ....shared.infrastructure.db import fabrica_sesiones
from ...nucleo.http_api import miembros_query_para
from ..application.servicio import TiempoRealService
from ..domain.posicion import PosicionCompartida
from .adaptadores import Hub
from .metricas import contadores, medir, resumen
from .repositorio import SqlPosicionStore
from .tablas import epoch

CAPACIDAD = 2048
_log = logging.getLogger("tiempo_real")


class Buzon:
    def __init__(self):
        self.pendientes: OrderedDict[tuple[str, str], tuple[PosicionCompartida, int]] = OrderedDict()
        self.despertar = asyncio.Event()
        self.en_curso: PosicionCompartida | None = None
        self.invalidada = False
        self.fallos_seguidos = 0
        self.rechazar_hasta = 0.0

    def admite(self, clave: tuple[str, str]) -> bool:
        return clave in self.pendientes or len(self.pendientes) < CAPACIDAD

    def admite_reporte(self, clave: tuple[str, str]) -> bool:
        return self.admite(clave) and time.monotonic() >= self.rechazar_hasta

    def agregar(self, p: PosicionCompartida) -> None:
        self.pendientes[p.viaje_id, p.miembro_id] = (p, 0)
        self.despertar.set()

    def purgar(self, coincide) -> None:
        for clave, (p, _) in list(self.pendientes.items()):
            if coincide(p):
                del self.pendientes[clave]
        if self.en_curso and coincide(self.en_curso):
            self.invalidada = True

    async def escribir(self) -> None:
        while True:
            if not self.pendientes:
                self.despertar.clear()
                await self.despertar.wait()
                continue
            clave, (p, reintentos) = self.pendientes.popitem(last=False)
            self.en_curso, self.invalidada = p, False
            inicio = time.monotonic()
            try:
                async with asyncio.timeout(8), fabrica_sesiones()() as s, s.begin():
                    await s.connection()
                    medir("sql_pool_wait_ms", time.monotonic() - inicio)
                    await servicio_para(s).persistir(p, lambda: not self.invalidada)
                self.fallos_seguidos, self.rechazar_hasta = 0, 0
                medir("db_upsert_ms", time.monotonic() - inicio)
                medir("persistence_lag_ms", (ahora() - p.recibida_en).total_seconds())
            except (TimeoutError, SQLAlchemyError):
                if contadores["persistence_write_errors"] == 0:
                    _log.warning("Falló una escritura GPS; se reintenta con espera acotada")
                contadores["persistence_write_errors"] += 1
                self.fallos_seguidos += 1
                if self.fallos_seguidos >= 3:
                    self.rechazar_hasta = time.monotonic() + 5
                await asyncio.sleep(min(2, 0.2 * 2 ** reintentos))
                if not self.invalidada and clave not in self.pendientes:
                    if reintentos < 4 and self.admite(clave):
                        self.pendientes[clave] = p, reintentos + 1
                        contadores["persistence_retry_count"] += 1
                    else:
                        contadores["persistence_dropped"] += 1
            finally:
                self.en_curso = None


class CambiosSesiones:
    def pausar(self, id: str) -> None:
        hub.pausar(id)

    def reanudar(self, id: str) -> None:
        hub.reanudar(id)

    def cerrar(self, id: str, reemplazada: bool) -> None:
        buzon.purgar(lambda p: p.sesion_id == id)
        hub.cerrar(id, reemplazada)

    def renovar(self, id, vence) -> None:
        hub.renovar(id, vence)


class RevocacionUbicaciones:
    def __init__(self, db: AsyncSession):
        self.store = SqlPosicionStore(db)

    async def eliminar(self, viaje_id: str, miembro_id: str | None) -> None:
        await self.store.eliminar(viaje_id, miembro_id)

    def pausar(self, viaje_id: str) -> None:
        hub.pausar_viaje(viaje_id)

    def reanudar(self, viaje_id: str) -> None:
        hub.reanudar_viaje(viaje_id)

    def revocar(self, viaje_id: str, miembro_id: str | None, generacion: int, retiro: bool) -> None:
        buzon.purgar(lambda p: p.viaje_id == viaje_id and (miembro_id is None or p.miembro_id == miembro_id))
        hub.revocar_viaje(viaje_id, miembro_id, generacion, retiro)
        contadores["revocations"] += 1


def servicio_para(db: AsyncSession) -> TiempoRealService:
    return TiempoRealService(SqlPosicionStore(db), miembros_query_para(db))


async def _medir_event_loop() -> None:
    while True:
        inicio = time.monotonic()
        await asyncio.sleep(1)
        medir("event_loop_lag_ms", time.monotonic() - inicio - 1)


hub = Hub()
buzon = Buzon()
cambios_de_sesion = CambiosSesiones()
process_epoch = 0
event_seq = 0
tareas: list[asyncio.Task] = []


def versionar() -> tuple[int, int]:
    global event_seq
    event_seq += 1
    return process_epoch, event_seq


async def iniciar() -> None:
    global hub, buzon, process_epoch, event_seq
    hub, buzon, event_seq = Hub(), Buzon(), 0
    async with fabrica_sesiones()() as db:
        process_epoch = (await db.execute(select(epoch.next_value()))).scalar_one()
    tareas.extend((asyncio.create_task(buzon.escribir()), asyncio.create_task(_medir_event_loop())))


async def detener() -> None:
    for tarea in tareas:
        tarea.cancel()
    await asyncio.gather(*tareas, return_exceptions=True)
    tareas.clear()


def metricas() -> dict:
    return {
        **resumen(), "ws_connections_active": sum(len(sockets) for sockets in hub.sesiones.values()),
        "rooms_active": len(hub.rooms), "persistence_pending_keys": len(buzon.pendientes),
        "persistence_degraded": time.monotonic() < buzon.rechazar_hasta,
    }
