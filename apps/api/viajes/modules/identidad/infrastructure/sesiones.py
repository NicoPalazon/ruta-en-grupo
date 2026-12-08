"""Persistencia SQL de sesión web y credenciales de un solo propósito."""

from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..application.sesiones import VIGENCIA_DISPOSITIVO, VIGENCIA_INTENTO, Dispositivo, Intento, Sesion
from .adaptadores import SqlUsuarioRepositorio
from .tablas import dispositivo_recordado as dispositivo
from .tablas import intento_activacion as intento
from .tablas import sesion_web as sesion
from .tablas import usuario


class SqlSesionesRepositorio:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def bloquear_usuario(self, usuario_id):
        fila = (await self.db.execute(select(usuario).where(usuario.c.id == usuario_id).with_for_update())).first()
        return SqlUsuarioRepositorio._dominio(fila) if fila else None

    @staticmethod
    def _sesion(fila):
        return Sesion(fila[sesion.c.id], fila[sesion.c.usuario_id], fila[sesion.c.dispositivo_id],
                      fila[sesion.c.vence_inactividad_en], fila[sesion.c.vence_absoluto_en],
                      fila[sesion.c.revocada_en], fila[sesion.c.reemplazada_por])

    async def activa(self, usuario_id):
        fila = (await self.db.execute(select(sesion).where(
            sesion.c.usuario_id == usuario_id, sesion.c.revocada_en.is_(None)))).mappings().first()
        return self._sesion(fila) if fila else None

    async def con_token(self, token_hash):
        if not token_hash:
            return None
        fila = (await self.db.execute(select(usuario, sesion).join(sesion, sesion.c.usuario_id == usuario.c.id)
                                      .where(sesion.c.token_hash == token_hash))).mappings().first()
        return (self._sesion(fila), SqlUsuarioRepositorio._dominio(fila)) if fila else None

    async def registrar_sesion(self, nueva, token_hash, instante):
        await self.db.execute(insert(sesion).values(
            id=nueva.id, usuario_id=nueva.usuario_id, dispositivo_id=nueva.dispositivo_id, token_hash=token_hash,
            creada_en=instante, ultima_actividad_en=instante, vence_inactividad_en=nueva.vence_inactividad_en,
            vence_absoluto_en=nueva.vence_absoluto_en))

    async def vincular_dispositivo(self, id, dispositivo_id):
        await self.db.execute(update(sesion).where(sesion.c.id == id).values(dispositivo_id=dispositivo_id))

    async def actividad(self, id, instante, vence):
        r = await self.db.execute(update(sesion).where(
            sesion.c.id == id, sesion.c.revocada_en.is_(None), sesion.c.vence_inactividad_en > instante,
            sesion.c.vence_absoluto_en > instante, sesion.c.ultima_actividad_en < instante,
        ).values(ultima_actividad_en=instante, vence_inactividad_en=vence))
        return r.rowcount == 1

    async def revocar(self, id, instante, reemplazo):
        await self.db.execute(update(sesion).where(sesion.c.id == id, sesion.c.revocada_en.is_(None))
                              .values(revocada_en=instante, reemplazada_por=reemplazo))

    async def dispositivo(self, token_hash, instante):
        if not token_hash:
            return None
        r = (await self.db.execute(select(dispositivo.c.id, dispositivo.c.usuario_id).where(
            dispositivo.c.token_hash == token_hash, dispositivo.c.vence_en > instante,
            dispositivo.c.revocado_en.is_(None)))).first()
        return Dispositivo(r.id, r.usuario_id) if r else None

    async def guardar_dispositivo(self, dispositivo_actual, token_hash, instante):
        datos = {"token_hash": token_hash, "vence_en": instante + VIGENCIA_DISPOSITIVO, "rotado_en": instante}
        await self.db.execute(pg_insert(dispositivo).values(
            id=dispositivo_actual.id, usuario_id=dispositivo_actual.usuario_id, **datos,
        ).on_conflict_do_update(index_elements=[dispositivo.c.id], set_=datos))

    async def revocar_dispositivo(self, id, instante):
        await self.db.execute(update(dispositivo).where(dispositivo.c.id == id).values(revocado_en=instante))

    async def intento(self, token_hash, instante):
        if not token_hash:
            return None
        r = (await self.db.execute(select(intento).where(intento.c.token_hash == token_hash,
                                                        intento.c.vence_en > instante))).first()
        return Intento(r.id, r.usuario_id, r.sesion_previa_id, r.dispositivo_id, r.dispositivo_hash, r.recordar) if r else None

    async def guardar_intento(self, nuevo, token_hash, instante):
        await self.db.execute(delete(intento).where(intento.c.vence_en <= instante))
        await self.db.execute(insert(intento).values(
            id=nuevo.id, usuario_id=nuevo.usuario_id, sesion_previa_id=nuevo.sesion_previa_id,
            dispositivo_id=nuevo.dispositivo_id, dispositivo_hash=nuevo.dispositivo_hash,
            recordar=nuevo.recordar, token_hash=token_hash, vence_en=instante + VIGENCIA_INTENTO))

    async def consumir_intento(self, token_hash):
        if not token_hash:
            return False
        r = await self.db.execute(delete(intento).where(intento.c.token_hash == token_hash))
        return r.rowcount == 1
