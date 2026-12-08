from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.infrastructure.sql import a_fecha as _d
from ....shared.infrastructure.sql import a_iso as _s
from ....shared.infrastructure.sql import upsert
from ..application.puertos import EnlaceInvitacionRepositorio, ViajeRepositorio
from ..domain.enlace_invitacion import EnlaceInvitacion
from ..domain.viaje import MiembroViaje, Viaje
from .tablas import enlace_invitacion, miembro_viaje, viaje


class SqlViajeRepositorio(ViajeRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def para_actualizar(self, id: str) -> Viaje | None:
        await self.s.execute(select(viaje.c.id).where(viaje.c.id == id).with_for_update())
        return await self.por_id(id)

    async def guardar(self, v: Viaje) -> None:
        await self.s.execute(upsert(viaje, {
            "id": v.id, "nombre": v.nombre, "descripcion": v.descripcion, "fecha_inicio": _d(v.fecha_inicio),
            "fecha_fin": _d(v.fecha_fin), "moneda_base": v.moneda_base, "zona_horaria": v.zona_horaria,
            "estado": v.estado, "creado_en": v.creado_en,
            "simplificacion_deudas": v.simplificacion_deudas,
            "lugar_inicial_mapa_id": v.lugar_inicial_mapa_id,
        }))
        for m in v.miembros:
            await self.s.execute(upsert(miembro_viaje, {
                "id": m.id, "viaje_id": v.id, "usuario_id": m.usuario_id, "rol": m.rol,
                "compartiendo_ubicacion": m.compartiendo_ubicacion, "estado": m.estado, "unido_en": m.unido_en,
                "consentimiento_generacion": m.consentimiento_generacion,
            }))

    async def por_id(self, id: str) -> Viaje | None:
        v = (await self.s.execute(select(viaje).where(viaje.c.id == id))).first()
        if not v:
            return None
        ms = (await self.s.execute(select(miembro_viaje).where(miembro_viaje.c.viaje_id == id))).all()
        return self._dominio(v, ms)

    async def de_usuario(self, usuario_id: str) -> list[Viaje]:
        ids = (await self.s.execute(select(miembro_viaje.c.viaje_id).where(
            miembro_viaje.c.usuario_id == usuario_id, miembro_viaje.c.estado == "ACTIVO"))).scalars().all()
        if not ids:
            return []
        vs = (await self.s.execute(select(viaje).where(viaje.c.id.in_(ids)).order_by(
            viaje.c.fecha_inicio.desc().nulls_first(), viaje.c.creado_en.desc()))).all()
        ms = (await self.s.execute(select(miembro_viaje).where(miembro_viaje.c.viaje_id.in_(ids)))).all()
        return [self._dominio(v, [m for m in ms if m.viaje_id == v.id]) for v in vs]

    @staticmethod
    def _dominio(v, ms) -> Viaje:
        return Viaje(v.id, v.nombre, v.descripcion, _s(v.fecha_inicio), _s(v.fecha_fin), v.moneda_base, v.zona_horaria,
                     v.estado, v.creado_en, [MiembroViaje(m.id, m.viaje_id, m.usuario_id, m.rol,
                                                          m.compartiendo_ubicacion, m.estado, m.unido_en, m.consentimiento_generacion) for m in ms],
                     v.simplificacion_deudas, v.lugar_inicial_mapa_id)


class SqlEnlaceInvitacionRepositorio(EnlaceInvitacionRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, e: EnlaceInvitacion) -> None:
        await self.s.execute(upsert(enlace_invitacion, {
            "viaje_id": e.viaje_id, "token": e.token, "creado_por_miembro_id": e.creado_por_miembro_id,
            "vence_en": e.vence_en, "revocado": e.revocado,
        }, claves=("viaje_id",)))

    async def _uno(self, condicion) -> EnlaceInvitacion | None:
        r = (await self.s.execute(select(enlace_invitacion).where(condicion))).first()
        return EnlaceInvitacion(r.viaje_id, r.token, r.creado_por_miembro_id, r.vence_en, r.revocado) if r else None

    async def por_viaje(self, viaje_id: str) -> EnlaceInvitacion | None:
        return await self._uno(enlace_invitacion.c.viaje_id == viaje_id)

    async def por_token(self, token: str) -> EnlaceInvitacion | None:
        return await self._uno(enlace_invitacion.c.token == token)
