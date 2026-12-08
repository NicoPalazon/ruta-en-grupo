"""Contrato JSON de ubicación. El socket nunca retiene una sesión SQL."""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from collections import OrderedDict
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from ....shared.domain.errores import DomainError
from ....shared.infrastructure.config import config
from ....shared.infrastructure.db import fabrica_sesiones
from ...identidad.http_api import cookie_sesion, verificar_sesion
from ..domain.posicion import INTERVALO_MINIMO_S, PosicionCompartida
from ..infrastructure import estado
from ..infrastructure.adaptadores import Conexion
from ..infrastructure.metricas import contadores, medir
from ..infrastructure.repositorio import SqlPosicionStore

router = APIRouter()
MAX_BYTES = 4096
CAPACIDAD_LIMITES = 8192
Referencia = Annotated[str, Field(max_length=80)] | Annotated[int, Field(ge=0, le=2**53-1)]


class Mensaje(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    viajeId: UUID
    ref: Referencia | None = None


class Reportar(Mensaje):
    tipo: Literal["posicion:reportar"]
    lat: float = Field(ge=-90, le=90, strict=True)
    lon: float = Field(ge=-180, le=180, strict=True)
    precisionMetros: float | None = Field(default=None, ge=0, le=100_000, strict=True)
    capturadaEn: AwareDatetime


class Suscribir(Mensaje):
    tipo: Literal["posiciones:suscribir"]


class Salir(Mensaje):
    tipo: Literal["posiciones:salir"]


class Liberar(Mensaje):
    tipo: Literal["publicacion:liberar"]


PROTOCOLO = TypeAdapter(Annotated[Reportar | Suscribir | Salir | Liberar, Field(discriminator="tipo")])
limites: OrderedDict[tuple[str, str], tuple[float, datetime, int]] = OrderedDict()


def _ack(c: Conexion, m: Mensaje | None, estado_ack: str, code: str | None = None, *, ref=None, **datos) -> None:
    if isinstance(m, Reportar):
        clave = {"aceptado": "accepted", "rechazado": "rejected", "ignorado": "ignored"}[estado_ack]
        contadores[f"reports_{clave}"] += 1
    c.encolar({"tipo": "ack", "ref": m.ref if m else ref, "estado": estado_ack,
               **({"viajeId": str(m.viajeId)} if m else {}), **({"code": code} if code else {}), **datos})


async def _reportar(c: Conexion, usuario_id: str, m: Reportar, viaje: str, revision: int) -> None:
    async with fabrica_sesiones()() as s:
        miembro, generacion, recibida = await estado.servicio_para(s).autorizar_reporte(viaje, usuario_id, m.capturadaEn)
        clave = viaje, miembro
        previo = limites.get(clave)
        captura_previa = previo[1] if previo and previo[2] == generacion else (
            await SqlPosicionStore(s).ultima_captura(viaje, miembro, generacion))
    if not estado.hub.disponible(c, revision, viaje):
        _ack(c, m, "rechazado", "TIEMPO_REAL_REINTENTAR")
        return
    instante = time.monotonic()
    while limites and next(iter(limites.values()))[0] <= instante - 90:
        limites.popitem(last=False)
    previo = limites.get(clave)
    if previo and instante - previo[0] < INTERVALO_MINIMO_S:
        _ack(c, m, "ignorado", "TIEMPO_REAL_FRECUENCIA")
        return
    if (previo and previo[2] == generacion and m.capturadaEn <= previo[1]) or (
            captura_previa and m.capturadaEn <= captura_previa):
        _ack(c, m, "ignorado", "TIEMPO_REAL_CAPTURA_REPETIDA")
        return
    if not estado.buzon.admite_reporte(clave) or (clave not in limites and len(limites) >= CAPACIDAD_LIMITES):
        _ack(c, m, "rechazado", "TIEMPO_REAL_SATURADO")
        return
    if not estado.hub.publicar_desde(c, viaje, miembro, instante):
        _ack(c, m, "ignorado", "TIEMPO_REAL_OTRA_PESTANA")
        return
    limites[clave] = instante, m.capturadaEn, generacion
    limites.move_to_end(clave)
    epoch, seq = estado.versionar()
    p = PosicionCompartida(viaje, miembro, usuario_id, m.lat, m.lon, m.precisionMetros,
                           m.capturadaEn, recibida, generacion, epoch, seq, c.sesion_id)
    estado.buzon.agregar(p)
    estado.hub.difundir({"tipo": "posicion:actualizada", "viajeId": viaje, **p.to_dict()})
    _ack(c, m, "aceptado", version=p.version)


async def _suscribir(c: Conexion, usuario_id: str, m: Suscribir, viaje: str, revision: int) -> None:
    inicio = time.monotonic()
    async with fabrica_sesiones()() as s:
        miembro = await estado.servicio_para(s).observador(viaje, usuario_id)
    if not estado.hub.disponible(c, revision, viaje):
        _ack(c, m, "rechazado", "TIEMPO_REAL_REINTENTAR")
        return
    sub = estado.hub.suscribir(c, viaje, miembro)
    try:
        async with fabrica_sesiones()() as s:
            posiciones = await estado.servicio_para(s).snapshot(viaje, usuario_id)
    except (DomainError, SQLAlchemyError):
        estado.hub.salir(c, viaje)
        raise
    if not c.cierre:
        estado.hub.snapshot(c, viaje, sub, posiciones, m.ref)
    medir("snapshot_latency_ms", time.monotonic() - inicio)


async def _leer(c: Conexion, token: str) -> None:
    ventana, cantidad = time.monotonic(), 0
    while not c.cierre:
        crudo = await c.ws.receive()
        if crudo["type"] == "websocket.disconnect":
            return
        texto = crudo.get("text")
        if texto is None or len(texto.encode()) > MAX_BYTES:
            c.cerrar(1009)
            return
        instante = time.monotonic()
        if instante - ventana >= 1:
            ventana, cantidad = instante, 0
        cantidad += 1
        if cantidad > 35:
            c.cerrar(1008)
            return
        m, ref = None, None
        es_reporte = False
        try:
            datos = json.loads(texto)
            if isinstance(datos, dict):
                es_reporte = datos.get("tipo") == "posicion:reportar"
                candidato = datos.get("ref")
                if (isinstance(candidato, str) and len(candidato) <= 80
                        or type(candidato) is int and 0 <= candidato <= 2**53-1):
                    ref = candidato
            m = PROTOCOLO.validate_python(datos)
            viaje = str(m.viajeId)
            revision = estado.hub.revision
            usuario = await verificar_sesion(token)
            if isinstance(m, Salir):
                estado.hub.salir(c, viaje)
            elif isinstance(m, Liberar):
                estado.hub.liberar(c, viaje)
            elif isinstance(m, Suscribir):
                await _suscribir(c, usuario.id, m, viaje, revision)
            else:
                await _reportar(c, usuario.id, m, viaje, revision)
        except (ValueError, ValidationError, RecursionError):
            if es_reporte and m is None:
                contadores["reports_rejected"] += 1
            _ack(c, m, "rechazado", "ENTRADA_INVALIDA", ref=ref)
        except DomainError as e:
            if e.tipo == "NO_AUTENTICADO":
                c.cerrar(4409 if e.code == "SESSION_REPLACED" else 4401)
                return
            _ack(c, m, "rechazado", e.code)
        except SQLAlchemyError:
            _ack(c, m, "rechazado", "TIEMPO_REAL_NO_DISPONIBLE")


# El hub y los permisos viven en el único worker de la V1.
PROTOCOLO_MAPA = "ruta.ubicacion.v1"
DURACION_PERMISO = 30
_permisos: dict[str, tuple[str, str, float, asyncio.TimerHandle]] = {}


class PermisoSocket(BaseModel):
    permiso: str


@router.post("/ws/permiso", response_model=PermisoSocket)
async def emitir_permiso(request: Request, response: Response) -> PermisoSocket:
    origen = request.headers.get("origin", "")
    if origen not in config().cors_origenes:
        raise DomainError("ORIGEN_NO_PERMITIDO", "Origen de conexión no permitido", "PROHIBIDO")
    token = request.cookies.get(cookie_sesion(), "")
    await verificar_sesion(token)
    if len(_permisos) >= 2048 or sum(1 for sesion, *_ in _permisos.values() if sesion == token) >= 8:
        raise DomainError("TIEMPO_REAL_DEMASIADOS_PERMISOS", "Volvé a intentar en unos segundos", "DEMASIADOS_INTENTOS")
    permiso = secrets.token_urlsafe(32)
    loop = asyncio.get_running_loop()
    vence = loop.time() + DURACION_PERMISO
    limpieza = loop.call_at(vence, _permisos.pop, permiso, None)
    _permisos[permiso] = token, origen, vence, limpieza
    response.headers["Cache-Control"] = "no-store"
    return PermisoSocket(permiso=permiso)


def consumir_permiso(protocolos: list[str], origen: str) -> str:
    if len(protocolos) != 2 or protocolos[0] != PROTOCOLO_MAPA:
        return ""
    datos = _permisos.get(protocolos[1])
    if not datos or datos[1] != origen:
        return ""
    token, _, vence, limpieza = _permisos.pop(protocolos[1])
    limpieza.cancel()
    return token if asyncio.get_running_loop().time() < vence else ""


@router.websocket("/ws")
async def socket(ws: WebSocket):
    origen = ws.headers.get("origin")
    if origen not in config().cors_origenes:
        await ws.close(code=4403)
        return
    protocolos = ws.scope.get("subprotocols", [])
    token = consumir_permiso(protocolos, origen) if protocolos else ws.cookies.get(cookie_sesion(), "")
    revision = estado.hub.revision
    try:
        usuario = await verificar_sesion(token)
    except (DomainError, SQLAlchemyError):
        await ws.close(code=4401)
        return
    if revision != estado.hub.revision or usuario.sesion_id in estado.hub.pausas_sesion:
        await ws.close(code=1013)
        return
    c = Conexion(ws, usuario.sesion_id, usuario.vence)
    estado.hub.registrar(c)
    try:
        await ws.accept(subprotocol=PROTOCOLO_MAPA if protocolos else None)
        lector = asyncio.create_task(_leer(c, token))
        escritor = asyncio.create_task(estado.hub.escribir(c))
        try:
            terminadas, _ = await asyncio.wait((lector, escritor), return_when=asyncio.FIRST_COMPLETED)
            if lector in terminadas and c.cierre and not escritor.done():
                await escritor
            for tarea in terminadas:
                tarea.result()
        finally:
            for tarea in (lector, escritor):
                tarea.cancel()
            await asyncio.gather(lector, escritor, return_exceptions=True)
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        estado.hub.retirar(c)
