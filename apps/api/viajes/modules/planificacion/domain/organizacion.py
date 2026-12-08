"""Reserva, Tarea, PuntoEncuentro y ParticipacionActividad."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ....shared.domain.errores import conflicto, invalido, prohibido
from ....shared.domain.ids import uuid7

TipoReserva = Literal["VUELO", "ALOJAMIENTO", "ENTRADA", "TRANSPORTE", "OTRO"]
EstadoReserva = Literal["PENDIENTE", "CONFIRMADA", "CANCELADA"]
EstadoTarea = Literal["PENDIENTE", "EN_CURSO", "COMPLETADA"]
EstadoParticipacion = Literal["CONFIRMADA", "CANCELADA"]


@dataclass
class Reserva:
    """Cargada a mano con su comprobante (sin integración con proveedores). El Documento del modelo es `comprobante_url`."""

    id: str
    viaje_id: str
    tipo: TipoReserva
    proveedor: str
    codigo_reserva: str | None
    fecha_reserva: str
    importe: int
    moneda: str
    estado: EstadoReserva
    comprobante_url: str | None
    actividad_id: str | None
    notas: str | None
    registrada_por_miembro_id: str

    @staticmethod
    def registrar(**p) -> Reserva:
        if p["importe"] < 0:
            raise invalido("PLANIFICACION_IMPORTE_INVALIDO", "Importe inválido")
        return Reserva(id=uuid7(), estado="PENDIENTE", **p)

    def confirmar(self) -> None:
        if self.estado == "CANCELADA":
            raise conflicto("PLANIFICACION_RESERVA_CANCELADA", "La reserva está cancelada")
        self.estado = "CONFIRMADA"

    def cancelar(self) -> None:
        self.estado = "CANCELADA"

    def to_dict(self) -> dict:
        return {"id": self.id, "tipo": self.tipo, "proveedor": self.proveedor, "codigoReserva": self.codigo_reserva,
                "fechaReserva": self.fecha_reserva, "importe": self.importe, "moneda": self.moneda, "estado": self.estado,
                "comprobanteUrl": self.comprobante_url, "actividadId": self.actividad_id, "notas": self.notas}


@dataclass
class Tarea:
    id: str
    viaje_id: str
    titulo: str
    descripcion: str | None
    fecha_limite: str | None
    estado: EstadoTarea
    responsable_id: str | None
    creada_por_miembro_id: str

    @staticmethod
    def crear(viaje_id: str, titulo: str, creada_por: str, descripcion: str | None = None,
              fecha_limite: str | None = None, responsable_id: str | None = None) -> Tarea:
        if not titulo.strip():
            raise invalido("PLANIFICACION_TITULO_REQUERIDO", "La tarea necesita un título")
        return Tarea(uuid7(), viaje_id, titulo.strip(), descripcion, fecha_limite, "PENDIENTE", responsable_id, creada_por)

    def asignar(self, miembro_id: str | None) -> None:
        self.responsable_id = miembro_id

    def _puede(self, miembro_id: str, es_org: bool) -> None:
        if not es_org and self.responsable_id is not None and self.responsable_id != miembro_id:
            raise prohibido("PLANIFICACION_TAREA_AJENA", "La tarea está asignada a otra persona")

    def iniciar(self, por: str, es_org: bool) -> None:
        self._puede(por, es_org)
        if self.estado == "COMPLETADA":
            raise conflicto("PLANIFICACION_TAREA_COMPLETADA", "La tarea ya está completada")
        self.estado = "EN_CURSO"

    def completar(self, por: str, es_org: bool) -> None:
        self._puede(por, es_org)
        self.estado = "COMPLETADA"

    def reabrir(self, por: str, es_org: bool) -> None:
        self._puede(por, es_org)
        self.estado = "PENDIENTE"

    def esta_vencida(self, hoy: str) -> bool:
        return self.estado != "COMPLETADA" and self.fecha_limite is not None and self.fecha_limite < hoy

    def to_dict(self, hoy: str) -> dict:
        return {"id": self.id, "titulo": self.titulo, "descripcion": self.descripcion, "fechaLimite": self.fecha_limite,
                "estado": self.estado, "responsableId": self.responsable_id, "vencida": self.esta_vencida(hoy)}


@dataclass
class PuntoEncuentro:
    id: str
    viaje_id: str
    actividad_id: str
    nombre: str
    fecha_hora: datetime
    ubicacion_id: str
    activo: bool = True

    @staticmethod
    def definir(viaje_id: str, actividad_id: str, nombre: str, fecha_hora: datetime, ubicacion_id: str) -> PuntoEncuentro:
        if not actividad_id:
            raise invalido("PLANIFICACION_ACTIVIDAD_REQUERIDA", "El encuentro necesita una actividad")
        if not nombre.strip():
            raise invalido("PLANIFICACION_NOMBRE_REQUERIDO", "El punto de encuentro necesita un nombre")
        return PuntoEncuentro(uuid7(), viaje_id, actividad_id, nombre.strip(), fecha_hora, ubicacion_id)

    def to_dict(self) -> dict:
        return {"id": self.id, "actividadId": self.actividad_id, "nombre": self.nombre, "fechaHora": self.fecha_hora.isoformat(), "ubicacionId": self.ubicacion_id}


@dataclass
class ParticipacionActividad:
    """«concepto asociativo» entre ActividadPlanificada y MiembroViaje."""

    actividad_id: str
    miembro_id: str
    estado: EstadoParticipacion
    observacion: str | None = None
