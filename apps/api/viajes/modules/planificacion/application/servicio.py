"""Casos de uso del CU4 · Armando el itinerario, más reservas, tareas y puntos de encuentro."""

from __future__ import annotations

from datetime import datetime

from ....shared.application.puertos import PublicadorEventos, UnidadDeTrabajo
from ....shared.domain.errores import conflicto, invalido, no_encontrado
from ....shared.domain.reloj import hoy_iso
from ...decisiones.public_api import DecisionesQuery
from ...finanzas.public_api import MonedasDelSistema
from ...nucleo.public_api import MiembroContexto, MiembrosQuery
from ..domain.itinerario import ActividadPlanificada, Itinerario
from ..domain.organizacion import ParticipacionActividad, PuntoEncuentro, Reserva, Tarea
from .puertos import ItinerarioRepositorio, ParticipacionRepositorio, PuntoEncuentroRepositorio, ReservaRepositorio, TareaRepositorio
from .ubicaciones import UbicacionesDelViaje


class PlanificacionService:
    def __init__(self, itinerarios: ItinerarioRepositorio, participaciones: ParticipacionRepositorio, reservas: ReservaRepositorio,
                 tareas: TareaRepositorio, puntos: PuntoEncuentroRepositorio, miembros: MiembrosQuery, decisiones: DecisionesQuery,
                 uow: UnidadDeTrabajo, bus: PublicadorEventos, ubicaciones: UbicacionesDelViaje, monedas: MonedasDelSistema):
        self.itinerarios, self.participaciones, self.reservas, self.tareas, self.puntos = itinerarios, participaciones, reservas, tareas, puntos
        self.miembros, self.decisiones, self.uow, self.bus = miembros, decisiones, uow, bus
        self.ubicaciones, self.monedas = ubicaciones, monedas

    async def _cargar(self, viaje_id: str) -> Itinerario:
        info = await self.miembros.info(viaje_id)
        return await self.itinerarios.cargar(viaje_id, info["fechaInicio"], info["fechaFin"])

    async def _confirmar(self, evento: str, viaje_id: str, id: str | None = None) -> None:
        await self.uow.confirmar()
        await self.bus.publicar(evento, viaje_id, id)  # type: ignore[arg-type]

    # ---------- Itinerario ----------

    async def itinerario(self, ctx: MiembroContexto) -> dict:
        it = await self._cargar(ctx.viaje_id)
        parts = await self.participaciones.de_actividades([a.id for a in it.todas()])
        lugares = await self._lugares(it)
        return {"dias": [{"id": d.id, "fecha": d.fecha, "notas": d.notas,
                          "actividades": [self._vista(a, d.fecha, parts, ctx.miembro_id, it, lugares) for a in d.actividades_activas]} for d in it.dias],
                "pendientes": [self._vista(a, None, parts, ctx.miembro_id, it, lugares) for a in it.pendientes if a.activa]}

    async def agenda(self, ctx: MiembroContexto, fecha: str) -> dict:
        it = await self._cargar(ctx.viaje_id)
        parts = await self.participaciones.de_actividades([a.id for a in it.todas()])
        lugares = await self._lugares(it)
        return {"fecha": fecha, "actividades": [self._vista(a, fecha, parts, ctx.miembro_id, it, lugares) for a in it.obtener_agenda(fecha)]}

    async def programar(self, ctx: MiembroContexto, fecha: str, hora_inicio: str, duracion_min: int, titulo: str | None,
                        notas: str | None, decision_id: str | None, ubicacion: dict | None, participante_ids: list[str] | None = None) -> dict:
        it = await self._cargar(ctx.viaje_id)
        u = await self.ubicaciones.resolver(ctx.viaje_id, ubicacion)
        if decision_id:
            # CU4: una Decision confirmada se materializa en una actividad (P3).
            d = await self.decisiones.decision_confirmada(ctx.viaje_id, decision_id)
            titulo = titulo or d["titulo"]
            u = u or d["ubicacionId"]
        if not titulo:
            raise invalido("PLANIFICACION_TITULO_REQUERIDO", "La actividad necesita un título o una decisión")
        a, adv = it.programar(fecha, titulo, hora_inicio, duracion_min, notas, decision_id, u)
        miembros = await self.miembros.ids_de_miembros(ctx.viaje_id)
        ids = miembros if participante_ids is None else set(participante_ids)
        if not ids or not ids <= miembros:
            raise invalido("PLANIFICACION_PARTICIPANTES_INVALIDOS", "Elegí al menos un participante del viaje")
        await self.itinerarios.guardar(it)
        for id in ids:
            await self.participaciones.guardar(ParticipacionActividad(a.id, id, "CONFIRMADA"))
        parts = await self.participaciones.de_actividades([x.id for x in it.todas()])
        await self._confirmar("itinerario.cambiado", ctx.viaje_id, a.id)
        lugares = await self._lugares(it)
        return {"actividad": self._vista(a, fecha, parts, ctx.miembro_id, it, lugares), "advertencias": adv}

    async def reprogramar(self, ctx: MiembroContexto, actividad_id: str, fecha: str, hora: str, duracion: int | None) -> dict:
        it = await self._cargar(ctx.viaje_id)
        a, adv = it.reprogramar(actividad_id, fecha, hora, duracion)
        await self.itinerarios.guardar(it)
        parts = await self.participaciones.de_actividades([x.id for x in it.todas()])
        await self._confirmar("itinerario.cambiado", ctx.viaje_id, a.id)
        lugares = await self._lugares(it)
        return {"actividad": self._vista(a, fecha, parts, ctx.miembro_id, it, lugares), "advertencias": adv}

    async def cancelar_actividad(self, ctx: MiembroContexto, actividad_id: str) -> None:
        it = await self._cargar(ctx.viaje_id)
        it.cancelar(actividad_id)
        p = await self.puntos.por_actividad(ctx.viaje_id, actividad_id)
        if p and p.activo:
            p.activo = False
            await self.puntos.guardar(p)
        await self.itinerarios.guardar(it)
        await self._confirmar("itinerario.cambiado", ctx.viaje_id, actividad_id)

    async def participar(self, ctx: MiembroContexto, actividad_id: str, va: bool, observacion: str | None) -> dict:
        it = await self._cargar(ctx.viaje_id)
        _, actividad = it.ubicar(actividad_id)
        if not actividad.activa:
            raise conflicto("PLANIFICACION_ACTIVIDAD_CANCELADA", "La actividad está cancelada")
        p = await self.participaciones.obtener(actividad_id, ctx.miembro_id) or ParticipacionActividad(actividad_id, ctx.miembro_id, "CONFIRMADA")
        p.estado = "CONFIRMADA" if va else "CANCELADA"
        if observacion is not None:
            p.observacion = observacion
        await self.participaciones.guardar(p)
        await self._confirmar("itinerario.cambiado", ctx.viaje_id, actividad_id)
        return {"actividadId": p.actividad_id, "miembroId": p.miembro_id, "estado": p.estado, "observacion": p.observacion}

    # ---------- Reservas ----------

    async def registrar_reserva(self, ctx: MiembroContexto, **datos) -> dict:
        if datos.get("actividad_id"):
            (await self._cargar(ctx.viaje_id)).ubicar(datos["actividad_id"])
        await self.monedas.validar(datos["moneda"])
        r = Reserva.registrar(viaje_id=ctx.viaje_id, registrada_por_miembro_id=ctx.miembro_id, **datos)
        await self.reservas.guardar(r)
        await self._confirmar("reserva.cambiada", ctx.viaje_id, r.id)
        return r.to_dict()

    async def listar_reservas(self, viaje_id: str) -> list[dict]:
        return [r.to_dict() for r in await self.reservas.de_viaje(viaje_id)]

    async def cambiar_estado_reserva(self, ctx: MiembroContexto, id: str, accion: str) -> dict:
        r = await self.reservas.por_id(ctx.viaje_id, id)
        if not r:
            raise no_encontrado("PLANIFICACION_RESERVA_NO_ENCONTRADA", "Reserva no encontrada")
        r.confirmar() if accion == "confirmar" else r.cancelar()
        await self.reservas.guardar(r)
        await self._confirmar("reserva.cambiada", ctx.viaje_id, r.id)
        return r.to_dict()

    # ---------- Tareas ----------

    async def _asegurar_miembro(self, viaje_id: str, miembro_id: str) -> None:
        if miembro_id not in await self.miembros.ids_de_miembros(viaje_id):
            raise no_encontrado("NUCLEO_MIEMBRO_NO_ENCONTRADO", "El responsable no pertenece al viaje")

    async def _tarea(self, viaje_id: str, id: str) -> Tarea:
        t = await self.tareas.por_id(viaje_id, id)
        if not t:
            raise no_encontrado("PLANIFICACION_TAREA_NO_ENCONTRADA", "Tarea no encontrada")
        return t

    async def crear_tarea(self, ctx: MiembroContexto, titulo: str, descripcion: str | None, fecha_limite: str | None, responsable_id: str | None) -> dict:
        if responsable_id:
            await self._asegurar_miembro(ctx.viaje_id, responsable_id)
        t = Tarea.crear(ctx.viaje_id, titulo, ctx.miembro_id, descripcion, fecha_limite, responsable_id)
        await self.tareas.guardar(t)
        await self._confirmar("tarea.cambiada", ctx.viaje_id, t.id)
        return t.to_dict(hoy_iso())

    async def listar_tareas(self, viaje_id: str) -> list[dict]:
        return [t.to_dict(hoy_iso()) for t in await self.tareas.de_viaje(viaje_id)]

    async def asignar_tarea(self, ctx: MiembroContexto, id: str, responsable_id: str | None) -> dict:
        t = await self._tarea(ctx.viaje_id, id)
        if responsable_id:
            await self._asegurar_miembro(ctx.viaje_id, responsable_id)
        t.asignar(responsable_id)
        await self.tareas.guardar(t)
        await self._confirmar("tarea.cambiada", ctx.viaje_id, t.id)
        return t.to_dict(hoy_iso())

    async def cambiar_estado_tarea(self, ctx: MiembroContexto, id: str, accion: str) -> dict:
        t = await self._tarea(ctx.viaje_id, id)
        getattr(t, accion)(ctx.miembro_id, ctx.es_organizador)
        await self.tareas.guardar(t)
        await self._confirmar("tarea.cambiada", ctx.viaje_id, t.id)
        return t.to_dict(hoy_iso())

    # ---------- Puntos de encuentro ----------

    async def definir_punto(self, ctx: MiembroContexto, actividad_id: str, nombre: str, fecha_hora: datetime, ubicacion: dict) -> dict:
        it = await self._cargar(ctx.viaje_id)
        _, a = it.ubicar(actividad_id)
        if not a.activa:
            raise conflicto("PLANIFICACION_ACTIVIDAD_CANCELADA", "La actividad está cancelada")
        previo = await self.puntos.por_actividad(ctx.viaje_id, actividad_id)
        if previo and previo.activo:
            raise conflicto("PLANIFICACION_ENCUENTRO_EXISTENTE", "La actividad ya tiene un encuentro; podés editarlo")
        p = PuntoEncuentro.definir(ctx.viaje_id, actividad_id, nombre, fecha_hora, await self.ubicaciones.resolver(ctx.viaje_id, ubicacion))  # type: ignore[arg-type]
        if previo:
            p.id = previo.id  # Mantener una única relación incluso después de quitar y volver a crear.
        await self.puntos.guardar(p)
        await self._confirmar("punto-encuentro.cambiado", ctx.viaje_id, p.id)
        return {**p.to_dict(), "ubicacion": (await self.ubicaciones.por_ids(ctx.viaje_id, [p.ubicacion_id]))[p.ubicacion_id]}

    async def actualizar_punto(self, ctx: MiembroContexto, id: str, nombre: str, fecha_hora: datetime, ubicacion: dict) -> dict:
        anterior = await self._punto(ctx.viaje_id, id)
        p = PuntoEncuentro.definir(ctx.viaje_id, anterior.actividad_id, nombre, fecha_hora, await self.ubicaciones.resolver(ctx.viaje_id, ubicacion))  # type: ignore[arg-type]
        p.id = anterior.id
        await self.puntos.guardar(p)
        await self._confirmar("punto-encuentro.cambiado", ctx.viaje_id, p.id)
        return {**p.to_dict(), "ubicacion": (await self.ubicaciones.por_ids(ctx.viaje_id, [p.ubicacion_id]))[p.ubicacion_id]}

    async def listar_puntos(self, viaje_id: str) -> list[dict]:
        puntos = await self.puntos.de_viaje(viaje_id)
        lugares = await self.ubicaciones.por_ids(viaje_id, list({p.ubicacion_id for p in puntos}))
        return [{**p.to_dict(), "ubicacion": lugares[p.ubicacion_id]} for p in puntos]

    async def _punto(self, viaje_id: str, id: str) -> PuntoEncuentro:
        p = await self.puntos.por_id(viaje_id, id)
        if not p or not p.activo:
            raise no_encontrado("PLANIFICACION_PUNTO_NO_ENCONTRADO", "Punto de encuentro no encontrado")
        return p

    async def reprogramar_punto(self, ctx: MiembroContexto, id: str, fecha_hora: datetime) -> dict:
        p = await self._punto(ctx.viaje_id, id)
        p.fecha_hora = fecha_hora
        await self.puntos.guardar(p)
        await self._confirmar("punto-encuentro.cambiado", ctx.viaje_id, p.id)
        return {**p.to_dict(), "ubicacion": (await self.ubicaciones.por_ids(ctx.viaje_id, [p.ubicacion_id]))[p.ubicacion_id]}

    async def eliminar_punto(self, ctx: MiembroContexto, id: str) -> None:
        p = await self._punto(ctx.viaje_id, id)
        p.activo = False
        await self.puntos.guardar(p)
        await self._confirmar("punto-encuentro.cambiado", ctx.viaje_id, p.id)

    async def _lugares(self, it: Itinerario) -> dict:
        return await self.ubicaciones.por_ids(it.viaje_id, list({a.ubicacion_id for a in it.todas() if a.ubicacion_id}))

    @staticmethod
    def _vista(a: ActividadPlanificada, fecha: str | None, parts: list[ParticipacionActividad], miembro_id: str, it: Itinerario, lugares: dict) -> dict:
        mias = [p for p in parts if p.actividad_id == a.id]
        dia = next((d for d in it.dias if d.id == a.dia_id), None)
        return {
            "id": a.id, "fecha": fecha, "titulo": a.titulo, "horaInicio": a.hora_inicio, "duracionMin": a.duracion_min,
            "notas": a.notas, "orden": a.orden, "ubicacionId": a.ubicacion_id, "ubicacion": lugares.get(a.ubicacion_id),
            "decisionId": a.decision_id, "estado": a.estado,
            "superposiciones": [s.id for s in dia.superposiciones(a)] if dia else [],
            "superposicionesPersonales": it.superposiciones_personales(a.id,
                {p.actividad_id for p in parts if p.miembro_id == miembro_id and p.estado == "CONFIRMADA"}),
            "participantes": [p.miembro_id for p in mias if p.estado == "CONFIRMADA"],
            "miParticipacion": next((p.estado for p in mias if p.miembro_id == miembro_id), None),
        }


class PlanificacionQuery:
    """Consulta PÚBLICA de Planificación para Mapa y Finanzas."""

    def __init__(self, itinerarios: ItinerarioRepositorio, puntos: PuntoEncuentroRepositorio, reservas: ReservaRepositorio, ubicaciones: UbicacionesDelViaje):
        self.itinerarios, self.puntos, self.reservas, self.ubicaciones = itinerarios, puntos, reservas, ubicaciones

    async def actividades_con_ubicacion(self, viaje_id: str) -> list[dict]:
        it = await self.itinerarios.cargar(viaje_id, None, None)
        lugares = await self.ubicaciones.por_ids(viaje_id, list({a.ubicacion_id for a in it.todas() if a.ubicacion_id}))
        return [{"id": a.id, "titulo": a.titulo, "fecha": d.fecha, "horaInicio": a.hora_inicio, "orden": a.orden, "ubicacion": lugares[a.ubicacion_id]}
                for d in it.dias for a in d.actividades_activas if a.ubicacion_id]

    async def puntos_encuentro(self, viaje_id: str) -> list[dict]:
        puntos = await self.puntos.de_viaje(viaje_id)
        lugares = await self.ubicaciones.por_ids(viaje_id, list({p.ubicacion_id for p in puntos}))
        return [{**p.to_dict(), "ubicacion": lugares[p.ubicacion_id]} for p in puntos]

    async def actividades_fuera_del_periodo(self, viaje_id: str, desde: str, hasta: str) -> list[str]:
        it = await self.itinerarios.cargar(viaje_id, None, None)
        return [f"{a.titulo} ({dia.fecha})" for dia in it.dias if not desde <= dia.fecha <= hasta
                for a in dia.actividades_activas]

    async def existe_actividad(self, viaje_id: str, actividad_id: str) -> bool:
        it = await self.itinerarios.cargar(viaje_id, None, None)
        return any(a.id == actividad_id for a in it.todas())
