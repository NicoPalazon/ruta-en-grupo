"""Modelos de respuesta (`response_model`) del módulo Planificación (ADR 0018).

Decisión de diseño: una actividad **programada** siempre tiene fecha, hora y duración;
una **pendiente** (decisión aún sin día) no tiene fecha ni hora. En lugar de un único modelo
con todo opcional, hay dos modelos que heredan de una base común. Así el contrato (y los
tipos del front) expresan la misma regla que el dominio.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from ....shared.interface.http import Salida
from ....shared.interface.ubicacion import UbicacionSalida
from ..domain.itinerario import EstadoActividad
from ..domain.organizacion import EstadoParticipacion, EstadoReserva, EstadoTarea, TipoReserva


class _ActividadBase(Salida):
    id: str
    titulo: str
    notas: str | None
    orden: int
    ubicacion_id: str | None
    ubicacion: UbicacionSalida | None
    decision_id: str | None
    estado: EstadoActividad
    superposiciones: list[str]
    superposiciones_personales: list[str]
    participantes: list[str]
    mi_participacion: EstadoParticipacion | None


class ActividadSalida(_ActividadBase):
    """Actividad con día y horario."""

    fecha: str
    hora_inicio: str
    duracion_min: int


class ActividadPendienteSalida(_ActividadBase):
    """Decisión incorporada al itinerario que todavía no tiene día ni hora."""

    fecha: None
    hora_inicio: None
    duracion_min: int | None


class DiaSalida(Salida):
    id: str
    fecha: str
    notas: str | None
    actividades: list[ActividadSalida]


class ItinerarioSalida(Salida):
    dias: list[DiaSalida]
    pendientes: list[ActividadPendienteSalida]


class AgendaSalida(Salida):
    fecha: str
    actividades: list[ActividadSalida]


class AdvertenciaSalida(Salida):
    """La superposición horaria avisa, no bloquea (regla P2 del itinerario)."""

    code: Literal["PLANIFICACION_SUPERPOSICION_HORARIA"]
    mensaje: str
    actividad_ids: list[str]


class ProgramacionSalida(Salida):
    actividad: ActividadSalida
    advertencias: list[AdvertenciaSalida]


class ParticipacionSalida(Salida):
    actividad_id: str
    miembro_id: str
    estado: EstadoParticipacion
    observacion: str | None


class ReservaSalida(Salida):
    id: str
    tipo: TipoReserva
    proveedor: str
    codigo_reserva: str | None
    fecha_reserva: date
    importe: int
    moneda: str
    estado: EstadoReserva
    comprobante_url: str | None
    actividad_id: str | None
    notas: str | None


class TareaSalida(Salida):
    id: str
    titulo: str
    descripcion: str | None
    fecha_limite: date | None
    estado: EstadoTarea
    responsable_id: str | None
    vencida: bool


class PuntoEncuentroSalida(Salida):
    id: str
    actividad_id: str
    nombre: str
    fecha_hora: str
    ubicacion_id: str
    ubicacion: UbicacionSalida
