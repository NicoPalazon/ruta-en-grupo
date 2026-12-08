import asyncio
from datetime import timedelta

import pytest

from viajes.modules.tiempo_real.infrastructure.adaptadores import CAPACIDAD_SALIDA, Conexion, Hub
from viajes.shared.domain.reloj import ahora


class Canal:
    def __init__(self, *, lento=False):
        self.lento = lento
        self.envios = asyncio.Queue()
        self.cierre = None

    async def send_json(self, mensaje):
        if self.lento:
            await asyncio.Event().wait()
        await self.envios.put(mensaje)

    async def close(self, code):
        self.cierre = code


@pytest.mark.asyncio
async def test_un_socket_lento_no_bloquea_a_otro_y_la_cola_es_acotada():
    hub = Hub()
    lento = Conexion(Canal(lento=True), "sesion-1", ahora() + timedelta(seconds=10))
    rapido = Conexion(Canal(), "sesion-2", ahora() + timedelta(seconds=10))
    for conexion in (lento, rapido):
        hub.registrar(conexion)
        sub = hub.suscribir(conexion, "v", conexion.sesion_id)
        hub.snapshot(conexion, "v", sub, [], "s")
    tareas = [asyncio.create_task(hub.escribir(c)) for c in (lento, rapido)]
    delta = {"tipo": "posicion:actualizada", "viajeId": "v", "miembroId": "m", "lat": 1}
    try:
        await asyncio.wait_for(rapido.ws.envios.get(), timeout=1)
        for lat in range(80):
            hub.difundir({**delta, "lat": lat})
        assert len(lento.salida) == 1
        ultimo = await asyncio.wait_for(rapido.ws.envios.get(), timeout=1)
        assert ultimo["lat"] == 79
        for _ in range(CAPACIDAD_SALIDA):
            lento.encolar({"tipo": "ack"})
        assert lento.cierre == 1013
    finally:
        for t in tareas:
            t.cancel()
        await asyncio.gather(*tareas, return_exceptions=True)
