"""Fan-out local y un escritor por conexión. Ninguna difusión espera al socket receptor."""

from __future__ import annotations

import asyncio
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import WebSocket

from ....shared.domain.reloj import ahora
from .metricas import contadores, medir, registrar_muestra

CAPACIDAD_SALIDA = 32
TIMEOUT_ENVIO = 5.0


@dataclass
class Suscripcion:
    miembro_id: str
    inicializando: bool = True
    buffer: dict[tuple[str, str], dict] = field(default_factory=dict)
    bajas: dict[str, int] = field(default_factory=dict)


@dataclass(eq=False)
class Conexion:
    ws: WebSocket
    sesion_id: str
    vence: datetime
    suscripciones: dict[str, Suscripcion] = field(default_factory=dict)
    salida: dict[object, tuple[dict, float]] = field(default_factory=dict)
    cambio: asyncio.Event = field(default_factory=asyncio.Event)
    cierre: int | None = None

    def encolar(self, mensaje: dict, clave: object | None = None) -> None:
        if self.cierre:
            return
        clave = object() if clave is None else clave
        if clave not in self.salida and len(self.salida) >= CAPACIDAD_SALIDA:
            contadores["slow_client_disconnects"] += 1
            self.cerrar(1013)
            return
        self.salida[clave] = mensaje, time.monotonic()
        registrar_muestra("per_socket_queue_depth", len(self.salida))
        self.cambio.set()

    def cerrar(self, codigo: int) -> None:
        self.cierre = codigo
        self.salida.clear()
        self.cambio.set()

    def purgar(self, viaje_id: str, miembro_id: str | None = None) -> None:
        for clave, (mensaje, inicio) in list(self.salida.items()):
            if mensaje.get("viajeId") != viaje_id:
                continue
            if miembro_id is None or mensaje.get("miembroId") == miembro_id and mensaje["tipo"] == "posicion:actualizada":
                del self.salida[clave]
            elif mensaje["tipo"] == "posiciones:snapshot":
                posiciones = [p for p in mensaje["posiciones"] if p["miembroId"] != miembro_id]
                self.salida[clave] = {**mensaje, "posiciones": posiciones}, inicio


class Hub:
    def __init__(self) -> None:
        self.rooms: dict[str, set[Conexion]] = defaultdict(set)
        self.sesiones: dict[str, set[Conexion]] = defaultdict(set)
        self.publicadores: dict[tuple[str, str], tuple[Conexion, float, str]] = {}
        self.pausas_sesion: set[str] = set()
        self.pausas_viaje: Counter[str] = Counter()
        self.revision = 0

    def registrar(self, conexion: Conexion) -> None:
        self.sesiones[conexion.sesion_id].add(conexion)

    def suscribir(self, c: Conexion, viaje: str, miembro: str) -> Suscripcion:
        self.salir(c, viaje)
        sub = Suscripcion(miembro)
        c.suscripciones[viaje] = sub
        self.rooms[viaje].add(c)
        return sub

    def snapshot(self, c: Conexion, viaje: str, sub: Suscripcion, posiciones: list[dict], ref: str | int) -> None:
        if c.suscripciones.get(viaje) is not sub:
            return
        filtradas = [p for p in posiciones if p["consentimientoGeneracion"] > sub.bajas.get(p["miembroId"], -1)]
        c.encolar({"tipo": "posiciones:snapshot", "viajeId": viaje, "ref": ref, "posiciones": filtradas})
        for clave, mensaje in sub.buffer.items():
            c.encolar(mensaje, (viaje, *clave))
        sub.inicializando = False
        sub.buffer.clear()
        sub.bajas.clear()

    def salir(self, c: Conexion, viaje: str) -> None:
        c.suscripciones.pop(viaje, None)
        if viaje in self.rooms:
            self.rooms[viaje].discard(c)
            if not self.rooms[viaje]:
                del self.rooms[viaje]
        c.purgar(viaje)

    def liberar(self, c: Conexion, viaje: str) -> None:
        clave = (c.sesion_id, viaje)
        turno = self.publicadores.get(clave)
        if turno and turno[0] is c:
            del self.publicadores[clave]

    def publicar_desde(self, c: Conexion, viaje: str, miembro: str, instante: float) -> bool:
        clave = (c.sesion_id, viaje)
        turno = self.publicadores.get(clave)
        if turno and turno[0] is not c and turno[1] > instante:
            return False
        if turno and turno[0] is not c:
            turno[0].encolar({"tipo": "publicacion:cedida", "viajeId": viaje})
        self.publicadores[clave] = c, instante + 10, miembro
        return True

    def retirar(self, c: Conexion) -> None:
        for viaje in list(c.suscripciones):
            self.salir(c, viaje)
        if c.sesion_id in self.sesiones:
            self.sesiones[c.sesion_id].discard(c)
            if not self.sesiones[c.sesion_id]:
                del self.sesiones[c.sesion_id]
        for clave, (dueno, _, _) in list(self.publicadores.items()):
            if dueno is c:
                del self.publicadores[clave]

    def difundir(self, mensaje: dict) -> None:
        inicio = time.monotonic()
        viaje, miembro = mensaje["viajeId"], mensaje["miembroId"]
        clave = (mensaje["tipo"], miembro)
        for c in self.rooms.get(viaje, ()):
            if c.cierre:
                continue
            sub = c.suscripciones[viaje]
            if sub.inicializando:
                if clave not in sub.buffer and len(sub.buffer) >= CAPACIDAD_SALIDA:
                    contadores["slow_client_disconnects"] += 1
                    c.cerrar(1013)
                    continue
                sub.buffer[clave] = mensaje
            else:
                c.encolar(mensaje, (viaje, *clave))
        medir("broadcast_enqueue_latency_ms", time.monotonic() - inicio)

    def pausar_viaje(self, viaje: str) -> None:
        self.revision += 1
        self.pausas_viaje[viaje] += 1

    def reanudar_viaje(self, viaje: str) -> None:
        self.revision += 1
        self.pausas_viaje[viaje] -= 1
        if self.pausas_viaje[viaje] <= 0:
            del self.pausas_viaje[viaje]
        for c in self.rooms.get(viaje, ()):
            c.cambio.set()

    def revocar_viaje(self, viaje: str, miembro: str | None, generacion: int, retiro: bool) -> None:
        for clave, (_, _, emisor) in list(self.publicadores.items()):
            if clave[1] == viaje and (miembro is None or emisor == miembro):
                del self.publicadores[clave]
        for c in list(self.rooms.get(viaje, ())):
            sub = c.suscripciones[viaje]
            if miembro is None or (retiro and sub.miembro_id == miembro):
                self.salir(c, viaje)
                c.encolar({"tipo": "posiciones:retiradas", "viajeId": viaje})
                continue
            sub.buffer.pop(("posicion:actualizada", miembro), None)
            if sub.inicializando:
                sub.bajas[miembro] = max(generacion, sub.bajas.get(miembro, -1))
            c.purgar(viaje, miembro)
        if miembro is not None:
            self.difundir({"tipo": "posicion:eliminada", "viajeId": viaje, "miembroId": miembro,
                           "consentimientoGeneracion": generacion})

    def pausar(self, id: str) -> None:
        self.revision += 1
        self.pausas_sesion.add(id)

    def reanudar(self, id: str) -> None:
        self.revision += 1
        self.pausas_sesion.discard(id)
        for c in self.sesiones.get(id, ()):
            c.cambio.set()

    def cerrar(self, id: str, reemplazada: bool) -> None:
        for c in list(self.sesiones.get(id, ())):
            c.cerrar(4409 if reemplazada else 4401)
            self.retirar(c)
        if reemplazada:
            contadores["session_takeovers"] += 1

    def renovar(self, id: str, vence: datetime) -> None:
        for c in self.sesiones.get(id, ()):
            c.vence = max(c.vence, vence)
            c.cambio.set()

    def disponible(self, c: Conexion, revision: int, viaje: str) -> bool:
        return (not c.cierre and c.vence > ahora() and revision == self.revision
                and c.sesion_id not in self.pausas_sesion and viaje not in self.pausas_viaje)

    async def escribir(self, c: Conexion) -> None:
        try:
            while not c.cierre:
                restante = (c.vence - ahora()).total_seconds()
                if restante <= 0:
                    c.cerrar(4401)
                    break
                c.cambio.clear()
                if c.sesion_id not in self.pausas_sesion:
                    elegibles = [(k, m, t) for k, (m, t) in c.salida.items()
                                 if m.get("viajeId") not in self.pausas_viaje or m["tipo"] == "posiciones:retiradas"]
                    siguiente = next((item for item in elegibles if item[1]["tipo"] != "posicion:actualizada"),
                                     elegibles[0] if elegibles else None)
                    if siguiente:
                        clave, mensaje, inicio = siguiente
                        del c.salida[clave]
                        async with asyncio.timeout(TIMEOUT_ENVIO):
                            await c.ws.send_json(mensaje)
                        medir("ws_delivery_latency_ms", time.monotonic() - inicio)
                        continue
                try:
                    await asyncio.wait_for(c.cambio.wait(), restante)
                except TimeoutError:
                    continue
        except TimeoutError:
            contadores["slow_client_disconnects"] += 1
            c.cerrar(1013)
        finally:
            self.retirar(c)
        if c.cierre:
            await c.ws.close(code=c.cierre)
