from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AnyHttpUrl, Field

from ....shared.interface.http import Entrada
from ....shared.interface.ubicacion import DatosUbicacion, UbicacionIn, UbicacionSalida
from ...nucleo.http_api import miembro_actual, organizador_actual
from ...nucleo.public_api import MiembroContexto
from ..application.servicio import PlanificacionService
from ..application.ubicaciones import UbicacionesService
from .deps import planificacion_service, ubicaciones_service
from .esquemas import (
    AgendaSalida,
    ItinerarioSalida,
    ParticipacionSalida,
    ProgramacionSalida,
    PuntoEncuentroSalida,
    ReservaSalida,
    TareaSalida,
)

router = APIRouter(prefix="/viajes/{viajeId}", tags=["planificación"])
Svc = PlanificacionService
HORA = r"^([01]\d|2[0-3]):[0-5]\d$"


@router.get("/ubicaciones", response_model=list[UbicacionSalida], summary="Lugares del viaje")
async def lugares(m: MiembroContexto = Depends(miembro_actual), s: UbicacionesService = Depends(ubicaciones_service)):
    return await s.listar(m.viaje_id)


@router.post("/ubicaciones", status_code=201, response_model=UbicacionSalida, summary="Agregar un lugar")
async def crear_lugar(b: DatosUbicacion, m: MiembroContexto = Depends(miembro_actual), s: UbicacionesService = Depends(ubicaciones_service)):
    return await s.crear(m, b.model_dump())


@router.put("/ubicaciones/{id}", response_model=UbicacionSalida, summary="Corregir un lugar")
async def corregir_lugar(id: UUID, b: DatosUbicacion, m: MiembroContexto = Depends(organizador_actual), s: UbicacionesService = Depends(ubicaciones_service)):
    return await s.corregir(m, str(id), b.model_dump())



class CrearActividad(Entrada):
    participante_ids: list[str] | None = Field(default=None, min_length=1, max_length=20)
    fecha: date
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    hora_inicio: str = Field(pattern=HORA)
    duracion_min: int = Field(ge=5, le=24 * 60)
    notas: str | None = Field(default=None, max_length=2000)
    decision_id: str | None = None
    ubicacion: UbicacionIn | None = None


class Reprogramar(Entrada):
    fecha: date
    hora_inicio: str = Field(pattern=HORA)
    duracion_min: int | None = Field(default=None, ge=5, le=24 * 60)


class Participacion(Entrada):
    va: bool
    observacion: str | None = Field(default=None, max_length=500)


class CrearReserva(Entrada):
    tipo: Literal["VUELO", "ALOJAMIENTO", "ENTRADA", "TRANSPORTE", "OTRO"]
    proveedor: str = Field(min_length=1, max_length=200)
    codigo_reserva: str | None = Field(default=None, max_length=100)
    fecha_reserva: date
    importe: int = Field(ge=0)
    moneda: str = Field(pattern=r"^[A-Z]{3}$")
    comprobante_url: AnyHttpUrl | None = None
    actividad_id: str | None = None
    notas: str | None = Field(default=None, max_length=2000)


class CrearTarea(Entrada):
    titulo: str = Field(min_length=1, max_length=200)
    descripcion: str | None = Field(default=None, max_length=2000)
    fecha_limite: date | None = None
    responsable_id: str | None = None


class Responsable(Entrada):
    responsable_id: str | None


class DatosPunto(Entrada):
    nombre: str = Field(min_length=1, max_length=200)
    fecha_hora: datetime
    ubicacion: UbicacionIn


class CrearPunto(DatosPunto):
    actividad_id: str = Field(min_length=1)


class FechaHora(Entrada):
    fecha_hora: datetime


@router.get("/itinerario", response_model=ItinerarioSalida, summary="Itinerario: días con actividades y pendientes")
async def itinerario(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(planificacion_service)):
    return await s.itinerario(m)


@router.get("/itinerario/agenda", response_model=AgendaSalida, summary="Agenda de un día")
async def agenda(fecha: date = Query(), m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(planificacion_service)):
    return await s.agenda(m, fecha.isoformat())


@router.post("/itinerario/actividades", status_code=201, response_model=ProgramacionSalida, summary="Agregar una actividad (CU4)")
async def programar(b: CrearActividad, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.programar(m, b.fecha.isoformat(), b.hora_inicio, b.duracion_min, b.titulo, b.notas, b.decision_id,
                             b.ubicacion.model_dump() if b.ubicacion else None, b.participante_ids)


@router.put("/itinerario/actividades/{id}/horario", response_model=ProgramacionSalida, summary="Cambiar día y horario")
async def reprogramar(id: str, b: Reprogramar, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.reprogramar(m, id, b.fecha.isoformat(), b.hora_inicio, b.duracion_min)


@router.post("/itinerario/actividades/{id}/cancelar", status_code=204)
async def cancelar(id: str, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    await s.cancelar_actividad(m, id)
    return Response(status_code=204)


@router.put("/itinerario/actividades/{id}/participacion", response_model=ParticipacionSalida, summary="Indicar si voy")
async def participar(id: str, b: Participacion, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(planificacion_service)):
    return await s.participar(m, id, b.va, b.observacion)


@router.get("/reservas", response_model=list[ReservaSalida], summary="Reservas del viaje")
async def reservas(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(planificacion_service)):
    return await s.listar_reservas(m.viaje_id)


@router.post("/reservas", status_code=201, response_model=ReservaSalida, summary="Registrar una reserva")
async def registrar_reserva(b: CrearReserva, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    d = b.model_dump()
    d["fecha_reserva"] = b.fecha_reserva.isoformat()
    d["comprobante_url"] = str(b.comprobante_url) if b.comprobante_url else None
    return await s.registrar_reserva(m, **d)


@router.post("/reservas/{id}/{accion}", response_model=ReservaSalida, summary="Confirmar o cancelar una reserva")
async def estado_reserva(id: str, accion: Literal["confirmar", "cancelar"], m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.cambiar_estado_reserva(m, id, accion)


@router.get("/tareas", response_model=list[TareaSalida], summary="Tareas del viaje")
async def tareas(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(planificacion_service)):
    return await s.listar_tareas(m.viaje_id)


@router.post("/tareas", status_code=201, response_model=TareaSalida, summary="Crear una tarea")
async def crear_tarea(b: CrearTarea, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.crear_tarea(m, b.titulo, b.descripcion, b.fecha_limite.isoformat() if b.fecha_limite else None, b.responsable_id)


@router.put("/tareas/{id}/responsable", response_model=TareaSalida, summary="Asignar responsable")
async def asignar(id: str, b: Responsable, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.asignar_tarea(m, id, b.responsable_id)


@router.post("/tareas/{id}/{accion}", response_model=TareaSalida, summary="Iniciar, completar o reabrir una tarea")
async def estado_tarea(id: str, accion: Literal["iniciar", "completar", "reabrir"], m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(planificacion_service)):
    return await s.cambiar_estado_tarea(m, id, accion)


@router.get("/puntos-encuentro", response_model=list[PuntoEncuentroSalida], summary="Puntos de encuentro")
async def puntos(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(planificacion_service)):
    return await s.listar_puntos(m.viaje_id)


@router.post("/puntos-encuentro", status_code=201, response_model=PuntoEncuentroSalida, summary="Definir un punto de encuentro")
async def definir_punto(b: CrearPunto, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.definir_punto(m, b.actividad_id, b.nombre, b.fecha_hora, b.ubicacion.model_dump())


@router.put("/puntos-encuentro/{id}", response_model=PuntoEncuentroSalida, summary="Editar un punto de encuentro")
async def actualizar_punto(id: str, b: DatosPunto, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.actualizar_punto(m, id, b.nombre, b.fecha_hora, b.ubicacion.model_dump())


@router.put("/puntos-encuentro/{id}/horario", response_model=PuntoEncuentroSalida, summary="Cambiar el horario de un punto")
async def reprogramar_punto(id: str, b: FechaHora, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    return await s.reprogramar_punto(m, id, b.fecha_hora)


@router.delete("/puntos-encuentro/{id}", status_code=204)
async def eliminar_punto(id: str, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(planificacion_service)):
    await s.eliminar_punto(m, id)
    return Response(status_code=204)
