from __future__ import annotations

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.infrastructure.sql import upsert
from ..application.puertos import ComentarioRepositorio, DecisionRepositorio, EncuestaRepositorio, PropuestaRepositorio
from ..domain.comentario import Comentario
from ..domain.decision import Decision
from ..domain.encuesta import Encuesta, OpcionEncuesta, Voto
from ..domain.propuesta import Propuesta, reconstituir
from .tablas import comentario, decision, encuesta, opcion_encuesta, propuesta, voto


class SqlPropuestaRepositorio(PropuestaRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, p: Propuesta) -> None:
        await self.s.execute(upsert(propuesta, {
            "id": p.id, "viaje_id": p.viaje_id, "autor_miembro_id": p.autor_miembro_id, "tipo": p.tipo, "titulo": p.titulo,
            "descripcion": p.descripcion, "enlace_referencia": p.enlace_referencia, "costo_estimado": p.costo_estimado,
            "datos": p.datos, "estado": p.estado, "fecha_creacion": p.fecha_creacion, "ubicacion_id": p.ubicacion_id,
        }))

    @staticmethod
    def _dominio(r) -> Propuesta:
        return reconstituir(r.tipo, id=r.id, viaje_id=r.viaje_id, autor_miembro_id=r.autor_miembro_id, titulo=r.titulo,
                            descripcion=r.descripcion, enlace_referencia=r.enlace_referencia, costo_estimado=r.costo_estimado,
                            ubicacion_id=r.ubicacion_id, datos=dict(r.datos or {}), estado=r.estado, fecha_creacion=r.fecha_creacion)

    async def por_id(self, viaje_id: str, id: str) -> Propuesta | None:
        r = (await self.s.execute(select(propuesta).where(propuesta.c.viaje_id == viaje_id, propuesta.c.id == id))).first()
        return self._dominio(r) if r else None

    async def por_ids(self, viaje_id: str, ids: list[str]) -> list[Propuesta]:
        if not ids:
            return []
        rs = await self.s.execute(select(propuesta).where(propuesta.c.viaje_id == viaje_id, propuesta.c.id.in_(ids)))
        return [self._dominio(r) for r in rs.all()]

    async def de_viaje(self, viaje_id: str) -> list[Propuesta]:
        rs = await self.s.execute(select(propuesta).where(propuesta.c.viaje_id == viaje_id).order_by(propuesta.c.fecha_creacion.desc()))
        return [self._dominio(r) for r in rs.all()]


class SqlEncuestaRepositorio(EncuestaRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, e: Encuesta) -> None:
        await self.s.execute(upsert(encuesta, {
            "id": e.id, "viaje_id": e.viaje_id, "pregunta": e.pregunta, "fecha_cierre": e.fecha_cierre,
            "estado": e.estado, "opcion_ganadora_id": e.opcion_ganadora_id,
            "creada_por_miembro_id": e.creada_por_miembro_id, "creada_en": e.creada_en, "cerrada_en": e.cerrada_en,
            "modo_respuesta": e.modo_respuesta, "resultado_aplicado": e.resultado_aplicado,
        }))
        await self.s.execute(pg_insert(opcion_encuesta).values([
            {"id": o.id, "encuesta_id": e.id, "propuesta_id": o.propuesta_id,
             "texto": o.texto, "efecto": o.efecto} for o in e.opciones
        ]).on_conflict_do_nothing(index_elements=[opcion_encuesta.c.id]))
        # Los votos se reemplazan en bloque dentro de la transacción (agregado completo).
        await self.s.execute(delete(voto).where(voto.c.opcion_id.in_(
            select(opcion_encuesta.c.id).where(opcion_encuesta.c.encuesta_id == e.id))))
        if e.votos:
            await self.s.execute(insert(voto).values([
                {"id": v.id, "opcion_id": v.opcion_id, "miembro_id": v.miembro_id,
                 "fecha_hora": v.fecha_hora} for v in e.votos
            ]))

    async def _hidratar(self, rs) -> list[Encuesta]:
        if not rs:
            return []
        ids = [r.id for r in rs]
        ops = (await self.s.execute(select(opcion_encuesta).where(opcion_encuesta.c.encuesta_id.in_(ids))
                                   .order_by(opcion_encuesta.c.encuesta_id, opcion_encuesta.c.id))).all()
        # encuesta_id se deriva para agrupar el resultado: ya no se almacena en voto.
        vs = (await self.s.execute(select(voto, opcion_encuesta.c.encuesta_id)
                                  .join(opcion_encuesta, voto.c.opcion_id == opcion_encuesta.c.id)
                                  .where(opcion_encuesta.c.encuesta_id.in_(ids))
                                  .order_by(opcion_encuesta.c.encuesta_id, voto.c.miembro_id, voto.c.opcion_id))).all()
        return [Encuesta(
            r.id, r.viaje_id, r.pregunta, r.fecha_cierre, r.estado,
            [OpcionEncuesta(o.id, o.propuesta_id, o.texto, o.efecto) for o in ops if o.encuesta_id == r.id],
            [Voto(v.id, v.opcion_id, v.miembro_id, v.fecha_hora) for v in vs if v.encuesta_id == r.id],
            r.opcion_ganadora_id, r.creada_por_miembro_id, r.creada_en, r.cerrada_en, r.modo_respuesta, r.resultado_aplicado,
        ) for r in rs]

    async def por_id(self, viaje_id: str, id: str) -> Encuesta | None:
        r = (await self.s.execute(select(encuesta).where(encuesta.c.viaje_id == viaje_id, encuesta.c.id == id))).first()
        return (await self._hidratar([r]))[0] if r else None

    async def para_actualizar(self, viaje_id: str, id: str) -> Encuesta | None:
        r = (await self.s.execute(select(encuesta).where(encuesta.c.viaje_id == viaje_id, encuesta.c.id == id).with_for_update())).first()
        return (await self._hidratar([r]))[0] if r else None

    async def de_viaje(self, viaje_id: str) -> list[Encuesta]:
        rs = (await self.s.execute(select(encuesta).where(encuesta.c.viaje_id == viaje_id).order_by(encuesta.c.creada_en.desc()))).all()
        return await self._hidratar(rs)


class SqlDecisionRepositorio(DecisionRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, d: Decision) -> None:
        await self.s.execute(upsert(decision, {
            "id": d.id, "viaje_id": d.viaje_id, "encuesta_id": d.encuesta_id, "propuesta_id": d.propuesta_id, "asunto": d.asunto,
            "observacion": d.observacion, "fecha_tomada": d.fecha_tomada, "estado": d.estado, "tomada_por_miembro_id": d.tomada_por_miembro_id,
        }))

    @staticmethod
    def _dominio(r) -> Decision:
        return Decision(r.id, r.viaje_id, r.encuesta_id, r.propuesta_id, r.asunto, r.observacion, r.fecha_tomada, r.estado, r.tomada_por_miembro_id)

    async def por_id(self, viaje_id: str, id: str) -> Decision | None:
        r = (await self.s.execute(select(decision).where(decision.c.viaje_id == viaje_id, decision.c.id == id))).first()
        return self._dominio(r) if r else None

    async def de_viaje(self, viaje_id: str) -> list[Decision]:
        rs = await self.s.execute(select(decision).where(decision.c.viaje_id == viaje_id).order_by(decision.c.fecha_tomada.desc()))
        return [self._dominio(r) for r in rs.all()]


class SqlComentarioRepositorio(ComentarioRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, c: Comentario) -> None:
        await self.s.execute(upsert(comentario, {
            "id": c.id, "viaje_id": c.viaje_id, "objetivo_tipo": c.objetivo_tipo, "objetivo_id": c.objetivo_id,
            "autor_miembro_id": c.autor_miembro_id, "texto": c.texto, "fecha_hora": c.fecha_hora,
            "editado_en": c.editado_en, "eliminado": c.eliminado,
        }))

    @staticmethod
    def _dominio(r) -> Comentario:
        return Comentario(r.id, r.viaje_id, r.objetivo_tipo, r.objetivo_id, r.autor_miembro_id, r.texto, r.fecha_hora, r.editado_en, r.eliminado)

    async def por_id(self, viaje_id: str, id: str) -> Comentario | None:
        r = (await self.s.execute(select(comentario).where(comentario.c.viaje_id == viaje_id, comentario.c.id == id))).first()
        return self._dominio(r) if r else None

    async def de_objetivo(self, viaje_id: str, tipo: str, objetivo_id: str) -> list[Comentario]:
        rs = await self.s.execute(select(comentario).where(
            comentario.c.viaje_id == viaje_id, comentario.c.objetivo_tipo == tipo, comentario.c.objetivo_id == objetivo_id,
            comentario.c.eliminado.is_(False)).order_by(comentario.c.fecha_hora))
        return [self._dominio(r) for r in rs.all()]
