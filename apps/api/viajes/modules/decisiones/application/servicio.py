"""Casos de uso del CU1 · Proponiendo y decidiendo en grupo."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from ....shared.application.puertos import PublicadorEventos, UnidadDeTrabajo
from ....shared.domain.errores import conflicto, no_encontrado, prohibido
from ....shared.domain.reloj import ahora
from ...nucleo.public_api import MiembroContexto, MiembrosQuery
from ..domain.comentario import Comentario
from ..domain.decision import Decision
from ..domain.encuesta import Encuesta
from ..domain.propuesta import Propuesta, crear_propuesta
from .puertos import ComentarioRepositorio, DecisionRepositorio, EncuestaRepositorio, PlanificadorActividades, PropuestaRepositorio, UbicacionesDePropuestas


def vista_propuesta(p: Propuesta, ubicaciones: dict | None = None) -> dict:
    return {"id": p.id, "tipo": p.tipo, "titulo": p.titulo, "descripcion": p.descripcion, "resumen": p.obtener_descripcion(),
            "enlaceReferencia": p.enlace_referencia, "costoEstimado": p.costo_estimado,
            "ubicacionId": p.ubicacion_id, "ubicacion": (ubicaciones or {}).get(p.ubicacion_id), "datos": p.datos, "estado": p.estado,
            "autorMiembroId": p.autor_miembro_id, "fechaCreacion": p.fecha_creacion.isoformat()}


def vista_decision(d: Decision, p: Propuesta | None, ubicaciones: dict | None = None) -> dict:
    return {"id": d.id, "asunto": d.asunto, "observacion": d.observacion, "estado": d.estado, "fechaTomada": d.fecha_tomada.isoformat(),
            "encuestaId": d.encuesta_id,
            "propuesta": {"id": p.id, "tipo": p.tipo, "titulo": p.titulo, "resumen": p.obtener_descripcion(),
                          "ubicacionId": p.ubicacion_id, "ubicacion": (ubicaciones or {}).get(p.ubicacion_id)} if p else None}


class DecisionesService:
    def __init__(self, propuestas: PropuestaRepositorio, encuestas: EncuestaRepositorio, decisiones: DecisionRepositorio,
                 comentarios: ComentarioRepositorio, uow: UnidadDeTrabajo, bus: PublicadorEventos, planificador: PlanificadorActividades, miembros: MiembrosQuery, ubicaciones: UbicacionesDePropuestas,
                 existe_actividad: Callable[[str, str], Awaitable[bool]]):
        self.propuestas, self.encuestas, self.decisiones, self.comentarios = propuestas, encuestas, decisiones, comentarios
        self.uow, self.bus, self.planificador, self.miembros = uow, bus, planificador, miembros
        self.ubicaciones = ubicaciones
        self.existe_actividad = existe_actividad

    # ---------- Propuestas ----------

    async def crear_propuesta(self, ctx: MiembroContexto, tipo: str, titulo: str, descripcion: str | None, enlace: str | None,
                              costo: int | None, ubicacion: dict | None, datos: dict[str, Any]) -> dict:
        p = crear_propuesta(tipo, ahora(), viaje_id=ctx.viaje_id, autor_miembro_id=ctx.miembro_id, titulo=titulo, descripcion=descripcion,
                            enlace_referencia=enlace, costo_estimado=costo, ubicacion_id=await self.ubicaciones.resolver(ctx.viaje_id, ubicacion), datos=datos)
        await self.propuestas.guardar(p)
        await self._confirmar("propuesta.cambiada", ctx.viaje_id, p.id)
        return vista_propuesta(p, await self._lugares(ctx.viaje_id, [p]))

    async def editar_propuesta(self, ctx: MiembroContexto, id: str, cambios: dict[str, Any]) -> dict:
        p = await self._propuesta(ctx.viaje_id, id)
        if "ubicacion" in cambios:
            cambios["ubicacion_id"] = await self.ubicaciones.resolver(ctx.viaje_id, cambios.pop("ubicacion"))
        p.editar(ctx.miembro_id, **cambios)
        await self.propuestas.guardar(p)
        await self._confirmar("propuesta.cambiada", ctx.viaje_id, p.id)
        return vista_propuesta(p, await self._lugares(ctx.viaje_id, [p]))

    async def descartar_propuesta(self, ctx: MiembroContexto, id: str) -> None:
        p = await self._propuesta(ctx.viaje_id, id)
        if p.autor_miembro_id != ctx.miembro_id and not ctx.es_organizador:
            raise prohibido("DECISIONES_SOLO_AUTOR", "Solo el autor o el organizador pueden descartarla")
        p.descartar()
        await self.propuestas.guardar(p)
        await self._confirmar("propuesta.cambiada", ctx.viaje_id, p.id)

    async def listar_propuestas(self, viaje_id: str) -> list[dict]:
        ps = await self.propuestas.de_viaje(viaje_id)
        lugares = await self._lugares(viaje_id, ps)
        return [vista_propuesta(p, lugares) for p in ps]

    # ---------- Encuestas y votos ----------

    async def abrir_encuesta(self, ctx: MiembroContexto, pregunta: str, propuesta_ids: list[str], fecha_cierre: datetime | None, modo_respuesta: str = "UNICA") -> dict:
        e = Encuesta.abrir(ctx.viaje_id, pregunta, propuesta_ids, fecha_cierre, ctx.miembro_id, ahora(), modo_respuesta)
        props = await self.propuestas.por_ids(ctx.viaje_id, [o.propuesta_id for o in e.opciones])
        if len(props) != len(set(propuesta_ids)):
            raise no_encontrado("DECISIONES_PROPUESTA_NO_ENCONTRADA", "Alguna propuesta no existe en este viaje")
        for p in props:
            p.marcar_en_votacion()
            await self.propuestas.guardar(p)
        await self.encuestas.guardar(e)
        await self._confirmar("encuesta.cambiada", ctx.viaje_id, e.id)
        return self._vista_encuesta(e, ctx.miembro_id, props, [])

    async def votar(self, ctx: MiembroContexto, encuesta_id: str, opcion_ids: list[str] | str) -> dict:
        e = await self._encuesta_vigente(ctx.viaje_id, encuesta_id)
        e.votar_opciones(ctx.miembro_id, [opcion_ids] if isinstance(opcion_ids, str) else opcion_ids, ahora())
        await self.encuestas.guardar(e)
        await self._confirmar("encuesta.cambiada", ctx.viaje_id, e.id)
        return await self.detalle_encuesta(ctx, e.id)

    async def retirar_voto(self, ctx: MiembroContexto, encuesta_id: str) -> None:
        e = await self._encuesta_vigente(ctx.viaje_id, encuesta_id)
        e.retirar_voto(ctx.miembro_id, ahora())
        await self.encuestas.guardar(e)
        await self._confirmar("encuesta.cambiada", ctx.viaje_id, e.id)

    async def cerrar_encuesta(self, ctx: MiembroContexto, encuesta_id: str) -> dict:
        e = await self._encuesta_vigente(ctx.viaje_id, encuesta_id)
        await self._cerrar_y_guardar(e)
        return await self.detalle_encuesta(ctx, e.id)

    async def desempatar(self, ctx: MiembroContexto, encuesta_id: str, opcion_id: str) -> dict:
        e = await self._encuesta_vigente(ctx.viaje_id, encuesta_id)
        e.desempatar(opcion_id)
        await self._aplicar_resultado(e)
        await self.encuestas.guardar(e)
        await self._confirmar("encuesta.cambiada", ctx.viaje_id, e.id)
        return await self.detalle_encuesta(ctx, e.id)

    async def reabrir_encuesta(self, ctx: MiembroContexto, encuesta_id: str) -> dict:
        e = await self._encuesta_vigente(ctx.viaje_id, encuesta_id)
        if any(d.encuesta_id == e.id and d.vigente for d in await self.decisiones.de_viaje(ctx.viaje_id)):
            raise prohibido("DECISIONES_DECISION_VIGENTE", "Hay una decisión confirmada: reabrí la decisión")
        await self._reabrir_encuesta_y_propuestas(e)
        await self._confirmar("encuesta.cambiada", ctx.viaje_id, e.id)
        return await self.detalle_encuesta(ctx, e.id)

    async def listar_encuestas(self, ctx: MiembroContexto) -> list[dict]:
        es = await self.encuestas.de_viaje(ctx.viaje_id)
        for i, e in enumerate(es):
            if e.debe_cerrarse(ahora()):
                es[i] = await self._encuesta_vigente(ctx.viaje_id, e.id)
        props = await self.propuestas.por_ids(ctx.viaje_id, list({o.propuesta_id for e in es for o in e.opciones}))
        ds = await self.decisiones.de_viaje(ctx.viaje_id)
        return [self._vista_encuesta(e, ctx.miembro_id, props, ds) for e in es]

    async def detalle_encuesta(self, ctx: MiembroContexto, encuesta_id: str) -> dict:
        e = await self._encuesta_vigente(ctx.viaje_id, encuesta_id)
        props = await self.propuestas.por_ids(ctx.viaje_id, [o.propuesta_id for o in e.opciones])
        return self._vista_encuesta(e, ctx.miembro_id, props, await self.decisiones.de_viaje(ctx.viaje_id))

    # ---------- Decisiones ----------

    async def confirmar_decision(self, ctx: MiembroContexto, propuesta_id: str, encuesta_id: str | None, asunto: str | None, observacion: str | None) -> dict:
        if not encuesta_id:
            raise conflicto("DECISIONES_VOTACION_REQUERIDA", "La propuesta se aprueba mediante una votación")
        e = await self._encuesta_vigente(ctx.viaje_id, encuesta_id)
        if e.estado == "EMPATADA":
            raise conflicto("DECISIONES_EMPATE_PENDIENTE", "Resolvé el empate primero")
        if e.estado == "CERRADA" and e.propuesta_ganadora_id() != propuesta_id:
            raise conflicto("DECISIONES_NO_ES_GANADORA", "La propuesta no es ganadora")
        if e.estado != "CERRADA" or e.propuesta_ganadora_id() != propuesta_id:
            raise conflicto("DECISIONES_RESULTADO_NO_APLICABLE", "La propuesta no es ganadora de una votación cerrada")
        await self._aplicar_resultado(e)
        d = next((d for d in await self.decisiones.de_viaje(ctx.viaje_id) if d.encuesta_id == e.id and d.vigente), None)
        if d is None:
            raise conflicto("DECISIONES_DECISION_NO_VIGENTE", "La aprobación ya no está vigente; abrí una nueva votación o reabrí la anterior")
        await self.encuestas.guardar(e)
        await self._confirmar("encuesta.cambiada", ctx.viaje_id, e.id)
        p = await self._propuesta(ctx.viaje_id, d.propuesta_id)
        return vista_decision(d, p, await self._lugares(ctx.viaje_id, [p]))

    async def reabrir_decision(self, ctx: MiembroContexto, decision_id: str) -> None:
        d = await self._decision(ctx.viaje_id, decision_id)
        p = await self._propuesta(ctx.viaje_id, d.propuesta_id)
        e = await self.encuestas.para_actualizar(ctx.viaje_id, d.encuesta_id) if d.encuesta_id else None
        await self.planificador.retirar(ctx.viaje_id, d.id)
        d.reabrir()
        if e:
            await self._reabrir_encuesta_y_propuestas(e, p.id)
        else:
            p.reabrir()
            await self.propuestas.guardar(p)
        await self.decisiones.guardar(d)
        await self._confirmar("decision.cambiada", ctx.viaje_id, d.id)
        if e:
            await self.bus.publicar("encuesta.cambiada", ctx.viaje_id, e.id)

    async def anular_decision(self, ctx: MiembroContexto, decision_id: str) -> None:
        d = await self._decision(ctx.viaje_id, decision_id)
        p = await self._propuesta(ctx.viaje_id, d.propuesta_id)
        await self.planificador.retirar(ctx.viaje_id, d.id)
        d.anular()
        p.reabrir()
        await self.decisiones.guardar(d)
        await self.propuestas.guardar(p)
        await self._confirmar("decision.cambiada", ctx.viaje_id, d.id)

    async def listar_decisiones(self, viaje_id: str) -> list[dict]:
        ds = await self.decisiones.de_viaje(viaje_id)
        props = {p.id: p for p in await self.propuestas.por_ids(viaje_id, [d.propuesta_id for d in ds])}
        lugares = await self._lugares(viaje_id, list(props.values()))
        return [vista_decision(d, props.get(d.propuesta_id), lugares) for d in ds]

    # ---------- Comentarios contextuales ----------

    async def comentar(self, ctx: MiembroContexto, objetivo_tipo: str, objetivo_id: str, texto: str) -> dict:
        if objetivo_tipo == "PROPUESTA":
            await self._propuesta(ctx.viaje_id, objetivo_id)
        if objetivo_tipo == "ACTIVIDAD" and not await self.existe_actividad(ctx.viaje_id, objetivo_id):
            raise no_encontrado("PLANIFICACION_ACTIVIDAD_NO_ENCONTRADA", "Actividad no encontrada")
        c = Comentario.escribir(ctx.viaje_id, objetivo_tipo, objetivo_id, ctx.miembro_id, texto, ahora())  # type: ignore[arg-type]
        await self.comentarios.guardar(c)
        await self._confirmar("comentario.creado", ctx.viaje_id, c.objetivo_id)
        return c.to_dict()

    async def editar_comentario(self, ctx: MiembroContexto, id: str, texto: str) -> dict:
        c = await self._comentario(ctx.viaje_id, id)
        c.editar(ctx.miembro_id, texto, ahora())
        await self.comentarios.guardar(c)
        await self._confirmar("comentario.creado", ctx.viaje_id, c.objetivo_id)
        return c.to_dict()

    async def eliminar_comentario(self, ctx: MiembroContexto, id: str) -> None:
        c = await self._comentario(ctx.viaje_id, id)
        c.eliminar(ctx.miembro_id, ctx.es_organizador)
        await self.comentarios.guardar(c)
        await self._confirmar("comentario.creado", ctx.viaje_id, c.objetivo_id)

    async def listar_comentarios(self, viaje_id: str, tipo: str, objetivo_id: str) -> list[dict]:
        return [c.to_dict() for c in await self.comentarios.de_objetivo(viaje_id, tipo, objetivo_id)]

    # ---------- helpers ----------

    async def _lugares(self, viaje_id: str, propuestas: list[Propuesta]) -> dict:
        return await self.ubicaciones.por_ids(viaje_id, list({p.ubicacion_id for p in propuestas if p.ubicacion_id}))

    async def _confirmar(self, evento: str, viaje_id: str, id: str | None = None) -> None:
        await self.uow.confirmar()
        await self.bus.publicar(evento, viaje_id, id)  # type: ignore[arg-type]
        if evento in ("encuesta.cambiada", "decision.cambiada"):
            await self.bus.publicar("itinerario.cambiado", viaje_id)
            await self.bus.publicar("propuesta.cambiada", viaje_id)
            await self.bus.publicar("decision.cambiada", viaje_id)

    async def _propuesta(self, viaje_id: str, id: str) -> Propuesta:
        p = await self.propuestas.por_id(viaje_id, id)
        if not p:
            raise no_encontrado("DECISIONES_PROPUESTA_NO_ENCONTRADA", "Propuesta no encontrada")
        return p

    async def _decision(self, viaje_id: str, id: str) -> Decision:
        d = await self.decisiones.por_id(viaje_id, id)
        if not d:
            raise no_encontrado("DECISIONES_DECISION_NO_ENCONTRADA", "Decisión no encontrada")
        return d

    async def _comentario(self, viaje_id: str, id: str) -> Comentario:
        c = await self.comentarios.por_id(viaje_id, id)
        if not c or c.eliminado:
            raise no_encontrado("DECISIONES_COMENTARIO_NO_ENCONTRADO", "Comentario no encontrado")
        return c

    async def _encuesta_vigente(self, viaje_id: str, id: str) -> Encuesta:
        """Carga la encuesta y, si su fecha de cierre pasó, la cierra (cierre perezoso)."""
        estado = await self.miembros.estado_para_actualizar(viaje_id)
        e = await self.encuestas.para_actualizar(viaje_id, id)
        if not e:
            raise no_encontrado("DECISIONES_ENCUESTA_NO_ENCONTRADA", "Votación no encontrada")
        if estado == "ACTIVO":
            await self._cerrar_si_vencio(e)
        return e

    async def _cerrar_si_vencio(self, e: Encuesta) -> None:
        if e.debe_cerrarse(ahora()):
            await self._cerrar_y_guardar(e)

    async def _cerrar_y_guardar(self, e: Encuesta) -> None:
        e.cerrar(ahora())
        await self._aplicar_resultado(e)
        await self.encuestas.guardar(e)
        await self._confirmar("encuesta.cambiada", e.viaje_id, e.id)

    async def _aplicar_resultado(self, e: Encuesta) -> None:
        ganadora = e.resultado_por_aplicar()
        if ganadora is None:
            return
        props = await self.propuestas.por_ids(e.viaje_id, list({o.propuesta_id for o in e.opciones}))
        for p in props:
            p.liberar_de_votacion()
        p = next(p for p in props if p.id == ganadora.propuesta_id)
        if ganadora.efecto == "RECHAZAR":
            p.descartar()
        else:
            p.marcar_decidida()
            d = Decision.confirmar(e.viaje_id, e.id, p.id, e.pregunta, e.creada_por_miembro_id, ahora())
            await self.decisiones.guardar(d)
            await self.planificador.incorporar(e.viaje_id, d.id, vista_propuesta(p))
        for p in props:
            await self.propuestas.guardar(p)
        e.marcar_resultado_aplicado()

    async def _reabrir_encuesta_y_propuestas(self, e: Encuesta, aprobada_id: str | None = None) -> None:
        props = await self.propuestas.por_ids(e.viaje_id, list({o.propuesta_id for o in e.opciones}))
        for p in props:
            propia_en_curso = e.estado in ("ABIERTA", "EMPATADA") and p.estado == "EN_VOTACION"
            aprobada_propia = p.id == aprobada_id and p.estado == "DECIDIDA"
            if p.estado not in ("ABIERTA", "DESCARTADA") and not propia_en_curso and not aprobada_propia:
                raise conflicto("DECISIONES_PROPUESTA_OCUPADA", "Una propuesta ya participa en otra votación o decisión vigente")
        for p in props:
            if p.estado != "EN_VOTACION":
                p.reabrir()
                p.marcar_en_votacion()
            await self.propuestas.guardar(p)
        e.reabrir()
        await self.encuestas.guardar(e)

    @staticmethod
    def _vista_encuesta(e: Encuesta, miembro_id: str, props: list[Propuesta], ds: list[Decision]) -> dict:
        conteo = {c["opcionId"]: c["votos"] for c in e.conteo()}
        por_id = {p.id: p for p in props}
        decision = next((d for d in ds if d.encuesta_id == e.id and d.vigente), None)
        return {
            "id": e.id, "pregunta": e.pregunta, "estado": e.estado,
            "fechaCierre": e.fecha_cierre.isoformat() if e.fecha_cierre else None,
            "totalVotos": len({v.miembro_id for v in e.votos}),
            "modoRespuesta": e.modo_respuesta, "resultadoAplicado": e.resultado_aplicado,
            "misVotos": [v.opcion_id for v in e.votos if v.miembro_id == miembro_id], "miVoto": next((v.opcion_id for v in e.votos if v.miembro_id == miembro_id), None),
            "opcionGanadoraId": e.opcion_ganadora_id, "propuestaGanadoraId": e.propuesta_ganadora_id(),
            "opcionesEmpatadas": e.opciones_lideres() if e.estado == "EMPATADA" else [],
            "decisionId": decision.id if decision else None, "creadaPorMiembroId": e.creada_por_miembro_id,
            "creadaEn": e.creada_en.isoformat(),
            "opciones": [{"id": o.id, "propuestaId": o.propuesta_id,
                          "titulo": o.texto or (por_id[o.propuesta_id].titulo if o.propuesta_id in por_id else "—"),
                          "efecto": o.efecto,
                          "tipo": por_id[o.propuesta_id].tipo if o.propuesta_id in por_id else None,
                          "votos": conteo[o.id]} for o in e.opciones_ordenadas()],
        }


class DecisionesQuery:
    """Consulta PÚBLICA de Decisiones para Planificación (CU4), Finanzas y Mapa."""

    def __init__(self, decisiones: DecisionRepositorio, propuestas: PropuestaRepositorio, ubicaciones: UbicacionesDePropuestas):
        self.decisiones, self.propuestas, self.ubicaciones = decisiones, propuestas, ubicaciones

    async def decision_confirmada(self, viaje_id: str, decision_id: str) -> dict:
        """P3: solo una Decision confirmada se materializa en actividad."""
        d = await self.decisiones.por_id(viaje_id, decision_id)
        if not d:
            raise no_encontrado("DECISIONES_DECISION_NO_ENCONTRADA", "Decisión no encontrada")
        if not d.vigente:
            raise conflicto("PLANIFICACION_DECISION_NO_CONFIRMADA", "La decisión no está confirmada")
        p = await self.propuestas.por_id(viaje_id, d.propuesta_id)
        assert p
        dur = p.datos.get("duracionEstimadaMin")
        return {"desde": p.datos.get("desde"), "hasta": p.datos.get("hasta"),
                "decisionId": d.id, "propuestaId": p.id, "tipo": p.tipo, "titulo": p.titulo, "descripcion": p.descripcion,
                "ubicacionId": p.ubicacion_id, "ubicacion": (await self.ubicaciones.por_ids(viaje_id, [p.ubicacion_id])).get(p.ubicacion_id) if p.ubicacion_id else None, "duracionEstimadaMin": dur if isinstance(dur, int) else None}

    async def lugares_propuestos(self, viaje_id: str) -> list[dict]:
        ps = [p for p in await self.propuestas.de_viaje(viaje_id) if p.ubicacion_id and p.estado != "DESCARTADA"]
        lugares = await self.ubicaciones.por_ids(viaje_id, list({p.ubicacion_id for p in ps}))
        return [{"propuestaId": p.id, "tipo": p.tipo, "titulo": p.titulo, "estado": p.estado, "ubicacion": lugares[p.ubicacion_id]} for p in ps]
