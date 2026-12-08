"""Modelos de respuesta (`response_model`) del módulo Núcleo.

Los servicios devuelven dicts; FastAPI los valida contra estos modelos, descarta lo no declarado
y los publica en OpenAPI. Desde ahí se generan los tipos del front (ver `Salida`).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from ....shared.interface.http import Salida
from ..domain.viaje import Rol


class ViajeSalida(Salida):
    id: str
    nombre: str
    descripcion: str | None
    fecha_inicio: date | None
    fecha_fin: date | None
    moneda_base: str
    zona_horaria: str
    estado: Literal["ACTIVO", "FINALIZADO"]


class ViajeResumenSalida(ViajeSalida):
    mi_rol: Rol
    cantidad_miembros: int
    compartiendo_ubicacion: bool


class YoEnElViaje(Salida):
    miembro_id: str
    usuario_id: str
    viaje_id: str
    rol: Rol
    es_organizador: bool
    compartiendo_ubicacion: bool


class MiembroSalida(Salida):
    id: str
    usuario_id: str
    nombre: str
    email: str
    rol: Rol
    compartiendo_ubicacion: bool


class InvitacionSalida(Salida):
    id: str
    email: str
    token: str
    estado: Literal["PENDIENTE", "ACEPTADA", "RECHAZADA", "CANCELADA"]
    fecha_vencimiento: str


class LugarMapaSalida(Salida):
    id: int
    nombre: str
    pais: str
    region: str | None
    latitud: float
    longitud: float


class ViajeDetalleSalida(ViajeSalida):
    yo: YoEnElViaje
    miembros: list[MiembroSalida]
    lugar_inicial_mapa: LugarMapaSalida | None
    invitaciones_pendientes: list[InvitacionSalida]


class ViajeReferencia(Salida):
    id: str
    nombre: str


class ViajeDeInvitacion(ViajeReferencia):
    fecha_inicio: date | None
    fecha_fin: date | None


class VistaInvitacionSalida(Salida):
    """Vista pública (sin sesión) de una invitación por enlace general."""

    viaje: ViajeDeInvitacion
    email: str | None
    tipo: Literal["ENLACE"]
    estado: Literal["PENDIENTE", "CANCELADA"]
    vigente: bool
    fecha_vencimiento: str
    cantidad_miembros: int


class EnlaceSalida(Salida):
    token: str
    fecha_vencimiento: str
    vigente: bool
    revocado: bool


class IngresoSalida(Salida):
    viaje_id: str
    miembro_id: str


class UbicacionCompartidaSalida(Salida):
    compartiendo_ubicacion: bool
