from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.domain.errores import conflicto
from ....shared.infrastructure.sql import a_fecha, a_iso, upsert
from ..application.puertos import ItinerarioRepositorio, ParticipacionRepositorio, PuntoEncuentroRepositorio, ReservaRepositorio, TareaRepositorio
from ..domain.itinerario import ActividadPlanificada, DiaViaje, Itinerario
from ..domain.organizacion import ParticipacionActividad, PuntoEncuentro, Reserva, Tarea
from .tablas import actividad_planificada, dia_viaje, participacion_actividad, punto_encuentro, reserva, tarea


class SqlItinerarioRepositorio(ItinerarioRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def cargar(self, viaje_id: str, desde: str | None, hasta: str | None) -> Itinerario:
        ds = (await self.s.execute(select(dia_viaje).where(dia_viaje.c.viaje_id == viaje_id).order_by(dia_viaje.c.fecha))).all()
        acts = (await self.s.execute(select(actividad_planificada).where(actividad_planificada.c.viaje_id == viaje_id))).all()
        dias = [DiaViaje(d.id, a_iso(d.fecha), d.notas, [
            ActividadPlanificada(a.id, a.dia_id, a.decision_id, a.titulo, a.hora_inicio, a.duracion_min, a.notas, a.orden,
                                 a.ubicacion_id, a.estado) for a in acts if a.dia_id == d.id]) for d in ds]
        for dia in dias:
            dia.ordenar_por_horario()
        pendientes = [ActividadPlanificada(a.id, None, a.decision_id, a.titulo, a.hora_inicio, a.duracion_min, a.notas, a.orden,
                          a.ubicacion_id, a.estado) for a in acts if a.dia_id is None]
        return Itinerario(viaje_id, dias, desde, hasta, pendientes)

    async def guardar(self, it: Itinerario) -> None:
        for d in it.dias:
            await self.s.execute(upsert(dia_viaje, {"id": d.id, "viaje_id": it.viaje_id, "fecha": a_fecha(d.fecha), "notas": d.notas}))
        for a in it.todas():
            await self.s.execute(upsert(actividad_planificada, {
                "id": a.id, "viaje_id": it.viaje_id, "dia_id": a.dia_id, "decision_id": a.decision_id, "titulo": a.titulo,
                "hora_inicio": a.hora_inicio, "duracion_min": a.duracion_min, "notas": a.notas, "orden": a.orden,
                "estado": a.estado, "ubicacion_id": a.ubicacion_id,
            }))
        # Los días nunca se borran desde acá: dos requests concurrentes podrían pisarse.


class SqlParticipacionRepositorio(ParticipacionRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, p: ParticipacionActividad) -> None:
        await self.s.execute(upsert(participacion_actividad, {"actividad_id": p.actividad_id, "miembro_id": p.miembro_id,
                                                              "estado": p.estado, "observacion": p.observacion}, ("actividad_id", "miembro_id")))

    async def obtener(self, actividad_id: str, miembro_id: str) -> ParticipacionActividad | None:
        r = (await self.s.execute(select(participacion_actividad).where(
            participacion_actividad.c.actividad_id == actividad_id, participacion_actividad.c.miembro_id == miembro_id))).first()
        return ParticipacionActividad(r.actividad_id, r.miembro_id, r.estado, r.observacion) if r else None

    async def de_actividades(self, ids: list[str]) -> list[ParticipacionActividad]:
        if not ids:
            return []
        rs = await self.s.execute(select(participacion_actividad).where(participacion_actividad.c.actividad_id.in_(ids)))
        return [ParticipacionActividad(r.actividad_id, r.miembro_id, r.estado, r.observacion) for r in rs.all()]


class SqlReservaRepositorio(ReservaRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, r: Reserva) -> None:
        fila = {**r.__dict__, "fecha_reserva": a_fecha(r.fecha_reserva)}
        await self.s.execute(upsert(reserva, fila))

    @staticmethod
    def _dominio(r) -> Reserva:
        return Reserva(r.id, r.viaje_id, r.tipo, r.proveedor, r.codigo_reserva, a_iso(r.fecha_reserva), r.importe, r.moneda, r.estado,
                       r.comprobante_url, r.actividad_id, r.notas, r.registrada_por_miembro_id)

    async def por_id(self, viaje_id: str, id: str) -> Reserva | None:
        r = (await self.s.execute(select(reserva).where(reserva.c.viaje_id == viaje_id, reserva.c.id == id))).first()
        return self._dominio(r) if r else None

    async def de_viaje(self, viaje_id: str) -> list[Reserva]:
        rs = await self.s.execute(select(reserva).where(reserva.c.viaje_id == viaje_id).order_by(reserva.c.fecha_reserva))
        return [self._dominio(r) for r in rs.all()]


class SqlTareaRepositorio(TareaRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, t: Tarea) -> None:
        await self.s.execute(upsert(tarea, {**t.__dict__, "fecha_limite": a_fecha(t.fecha_limite)}))

    @staticmethod
    def _dominio(r) -> Tarea:
        return Tarea(r.id, r.viaje_id, r.titulo, r.descripcion, a_iso(r.fecha_limite), r.estado, r.responsable_id, r.creada_por_miembro_id)

    async def por_id(self, viaje_id: str, id: str) -> Tarea | None:
        r = (await self.s.execute(select(tarea).where(tarea.c.viaje_id == viaje_id, tarea.c.id == id))).first()
        return self._dominio(r) if r else None

    async def de_viaje(self, viaje_id: str) -> list[Tarea]:
        rs = await self.s.execute(select(tarea).where(tarea.c.viaje_id == viaje_id).order_by(tarea.c.fecha_limite.nulls_last()))
        return [self._dominio(r) for r in rs.all()]


class SqlPuntoEncuentroRepositorio(PuntoEncuentroRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, p: PuntoEncuentro) -> None:
        try:
            await self.s.execute(upsert(punto_encuentro, {"id": p.id, "viaje_id": p.viaje_id, "actividad_id": p.actividad_id,
                "nombre": p.nombre, "fecha_hora": p.fecha_hora, "activo": p.activo, "ubicacion_id": p.ubicacion_id}))
        except IntegrityError as e:
            if "punto_encuentro_actividad_uq" in str(e.orig):
                raise conflicto("PLANIFICACION_ENCUENTRO_EXISTENTE", "La actividad ya tiene un encuentro") from e
            raise

    @staticmethod
    def _dominio(r) -> PuntoEncuentro:
        return PuntoEncuentro(r.id, r.viaje_id, r.actividad_id, r.nombre, r.fecha_hora, r.ubicacion_id, r.activo)  # type: ignore[arg-type]

    async def por_actividad(self, viaje_id: str, actividad_id: str) -> PuntoEncuentro | None:
        r = (await self.s.execute(select(punto_encuentro).where(
            punto_encuentro.c.viaje_id == viaje_id, punto_encuentro.c.actividad_id == actividad_id))).first()
        return self._dominio(r) if r else None

    async def por_id(self, viaje_id: str, id: str) -> PuntoEncuentro | None:
        r = (await self.s.execute(select(punto_encuentro).where(punto_encuentro.c.viaje_id == viaje_id, punto_encuentro.c.id == id))).first()
        return self._dominio(r) if r else None

    async def de_viaje(self, viaje_id: str) -> list[PuntoEncuentro]:
        rs = await self.s.execute(select(punto_encuentro).join(actividad_planificada,
            punto_encuentro.c.actividad_id == actividad_planificada.c.id).where(
            punto_encuentro.c.viaje_id == viaje_id, punto_encuentro.c.activo.is_(True), actividad_planificada.c.estado == "PROGRAMADA")
                                  .order_by(punto_encuentro.c.fecha_hora))
        return [self._dominio(r) for r in rs.all()]
