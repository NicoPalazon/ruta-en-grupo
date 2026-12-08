"""Agregado Itinerario: Itinerario 1 — 1..* DiaViaje 1 — 0..* ActividadPlanificada.

P1: los días están dentro del período del viaje · P2: superposición = advertencia, no bloqueo ·
P3: una Decision se materializa en a lo sumo una actividad.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from ....shared.domain.errores import conflicto, invalido, no_encontrado
from ....shared.domain.ids import uuid7

EstadoActividad = Literal["PROGRAMADA", "POR_PROGRAMAR", "CANCELADA"]

_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


@dataclass
class ActividadPlanificada:
    id: str
    dia_id: str | None
    decision_id: str | None
    titulo: str
    hora_inicio: str | None
    duracion_min: int | None
    notas: str | None
    orden: int
    ubicacion_id: str | None
    estado: EstadoActividad = "PROGRAMADA"

    @property
    def inicio_min(self) -> int:
        h, m = map(int, (self.hora_inicio or "00:00").split(":"))
        return h * 60 + m

    @property
    def fin_min(self) -> int:
        return self.inicio_min + (self.duracion_min or 0)

    @property
    def activa(self) -> bool:
        return self.estado != "CANCELADA"

    def se_superpone_con(self, o: ActividadPlanificada) -> bool:
        return self.inicio_min < o.fin_min and o.inicio_min < self.fin_min


@dataclass
class DiaViaje:
    id: str
    fecha: str
    notas: str | None = None
    actividades: list[ActividadPlanificada] = field(default_factory=list)

    @property
    def actividades_activas(self) -> list[ActividadPlanificada]:
        return sorted((a for a in self.actividades if a.estado == "PROGRAMADA"), key=lambda a: (a.inicio_min, a.orden, a.id))

    def agregar_actividad(self, a: ActividadPlanificada) -> None:
        a.dia_id = self.id
        self.actividades.append(a)
        self.ordenar_por_horario()

    def quitar_actividad(self, id: str) -> None:
        self.actividades = [a for a in self.actividades if a.id != id]

    def ordenar_por_horario(self) -> None:
        for i, a in enumerate(self.actividades_activas):
            a.orden = i + 1

    def superposiciones(self, a: ActividadPlanificada) -> list[ActividadPlanificada]:
        return [o for o in self.actividades_activas if o.id != a.id and o.se_superpone_con(a)]


def _validar_horario(hora: str, dur: int) -> None:
    if not _HORA.match(hora):
        raise invalido("PLANIFICACION_HORA_INVALIDA", "Hora inválida (HH:MM)")
    if dur <= 0:
        raise invalido("PLANIFICACION_DURACION_INVALIDA", "Duración inválida")


@dataclass
class Itinerario:
    viaje_id: str
    dias: list[DiaViaje]
    desde: str | None = None
    hasta: str | None = None
    pendientes: list[ActividadPlanificada] = field(default_factory=list)

    def agregar_dia(self, fecha: str) -> DiaViaje:
        if (self.desde and fecha < self.desde) or (self.hasta and fecha > self.hasta):
            raise invalido("PLANIFICACION_DIA_FUERA_DEL_VIAJE", f"El {fecha} está fuera del período del viaje")  # P1 / CU4 2.1
        existente = next((d for d in self.dias if d.fecha == fecha), None)
        if existente:
            return existente
        d = DiaViaje(uuid7(), fecha)
        self.dias.append(d)
        self.dias.sort(key=lambda x: x.fecha)
        return d

    def programar(self, fecha: str, titulo: str, hora_inicio: str, duracion_min: int, notas: str | None = None,
                  decision_id: str | None = None, ubicacion_id: str | None = None) -> tuple[ActividadPlanificada, list[dict]]:
        if not (titulo or "").strip():
            raise invalido("PLANIFICACION_TITULO_REQUERIDO", "La actividad necesita un título")
        if decision_id and any(a.decision_id == decision_id and a.activa for a in self.todas()):
            raise conflicto("PLANIFICACION_DECISION_YA_PLANIFICADA", "Esa decisión ya está en el itinerario")  # P3
        _validar_horario(hora_inicio, duracion_min)
        dia = self.agregar_dia(fecha)
        a = ActividadPlanificada(uuid7(), dia.id, decision_id, titulo.strip(), hora_inicio, duracion_min, notas, 0, ubicacion_id)
        dia.agregar_actividad(a)
        return a, self._advertencias(dia, a)

    def incorporar_pendiente(self, titulo: str, decision_id: str, duracion: int | None, ubicacion_id: str | None) -> ActividadPlanificada:
        if any(a.decision_id == decision_id and a.activa for a in self.todas()):
            raise conflicto("PLANIFICACION_DECISION_YA_PLANIFICADA", "La decisión ya está en el itinerario")
        a = ActividadPlanificada(uuid7(), None, decision_id, titulo, None, duracion, None, 0, ubicacion_id, "POR_PROGRAMAR")
        self.pendientes.append(a)
        return a

    def reprogramar(self, actividad_id: str, fecha: str, hora_inicio: str, duracion_min: int | None = None):
        dia, a = self.ubicar(actividad_id)
        if not a.activa:
            raise conflicto("PLANIFICACION_ACTIVIDAD_CANCELADA", "La actividad está cancelada")
        _validar_horario(hora_inicio, duracion_min or a.duracion_min or 0)
        destino = self.agregar_dia(fecha)
        a.hora_inicio = hora_inicio
        if duracion_min:
            a.duracion_min = duracion_min
        a.estado = "PROGRAMADA"
        if destino is not dia:
            if dia:
                dia.quitar_actividad(a.id)
            else:
                self.pendientes = [p for p in self.pendientes if p.id != a.id]
            destino.agregar_actividad(a)
        if dia:
            dia.ordenar_por_horario()
        destino.ordenar_por_horario()
        return a, self._advertencias(destino, a)

    def cancelar(self, actividad_id: str) -> None:
        dia, a = self.ubicar(actividad_id)
        a.estado = "CANCELADA"
        if dia:
            dia.ordenar_por_horario()

    def obtener_agenda(self, fecha: str) -> list[ActividadPlanificada]:
        d = next((d for d in self.dias if d.fecha == fecha), None)
        return d.actividades_activas if d else []

    def todas(self) -> list[ActividadPlanificada]:
        return [a for d in self.dias for a in d.actividades] + self.pendientes

    def superposiciones_personales(self, actividad_id: str, asignadas: set[str]) -> list[str]:
        # Coordenada absoluta en minutos: incluye cruces entre días, sin bloquear.
        fechas = {d.id: date.fromisoformat(d.fecha).toordinal() * 1440 for d in self.dias}
        programadas = [a for a in self.todas() if a.estado == "PROGRAMADA" and a.id in asignadas]
        actual = next((a for a in programadas if a.id == actividad_id), None)
        if not actual:
            return []
        inicio = fechas[actual.dia_id] + actual.inicio_min
        fin = inicio + (actual.duracion_min or 0)
        return [a.id for a in programadas if a.id != actual.id
                and inicio < fechas[a.dia_id] + a.fin_min
                and fechas[a.dia_id] + a.inicio_min < fin]

    def ubicar(self, actividad_id: str) -> tuple[DiaViaje | None, ActividadPlanificada]:
        for d in self.dias:
            for a in d.actividades:
                if a.id == actividad_id:
                    return d, a
        for a in self.pendientes:
            if a.id == actividad_id:
                return None, a
        raise no_encontrado("PLANIFICACION_ACTIVIDAD_NO_ENCONTRADA", "Actividad no encontrada")

    @staticmethod
    def _advertencias(dia: DiaViaje, a: ActividadPlanificada) -> list[dict]:
        sup = dia.superposiciones(a)
        if not sup:
            return []
        return [{"code": "PLANIFICACION_SUPERPOSICION_HORARIA", "mensaje": "Se superpone con: " + ", ".join(s.titulo for s in sup),
                 "actividadIds": [s.id for s in sup]}]
