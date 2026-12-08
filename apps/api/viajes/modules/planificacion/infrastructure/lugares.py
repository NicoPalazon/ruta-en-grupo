from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.domain.errores import conflicto
from ....shared.domain.ubicacion import Ubicacion
from ....shared.infrastructure.sql import upsert
from ..application.ubicaciones import LugarRepositorio
from ..domain.lugar import LugarDelViaje
from .tablas import ubicacion


class SqlLugarRepositorio(LugarRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    @staticmethod
    def _dominio(r) -> LugarDelViaje:
        return LugarDelViaje(r.id, r.viaje_id, Ubicacion(r.nombre, r.direccion, r.latitud, r.longitud))

    async def guardar(self, lugar: LugarDelViaje) -> None:
        try:
            await self.s.execute(upsert(ubicacion, {"id": lugar.id, "viaje_id": lugar.viaje_id, **lugar.datos.to_dict()}))
        except IntegrityError as e:
            if "ubicacion_datos_uq" in str(e.orig):
                raise conflicto("PLANIFICACION_UBICACION_DUPLICADA", "Ya existe ese lugar; elegilo desde el catálogo") from e
            raise

    async def por_ids(self, viaje_id: str, ids: list[str]) -> list[LugarDelViaje]:
        if not ids:
            return []
        rs = (await self.s.execute(select(ubicacion).where(ubicacion.c.viaje_id == viaje_id, ubicacion.c.id.in_(ids)))).all()
        return [self._dominio(r) for r in rs]

    async def de_viaje(self, viaje_id: str) -> list[LugarDelViaje]:
        rs = (await self.s.execute(select(ubicacion).where(ubicacion.c.viaje_id == viaje_id).order_by(ubicacion.c.nombre, ubicacion.c.id))).all()
        return [self._dominio(r) for r in rs]

    async def obtener_o_crear(self, viaje_id: str, datos: Ubicacion) -> LugarDelViaje:
        nuevo = LugarDelViaje.crear(viaje_id, datos)
        id = (await self.s.execute(insert(ubicacion).values(id=nuevo.id, viaje_id=viaje_id, **datos.to_dict())
                                  .on_conflict_do_nothing(constraint="ubicacion_datos_uq").returning(ubicacion.c.id))).scalar_one_or_none()
        if id:
            return nuevo
        r = (await self.s.execute(select(ubicacion).where(
            ubicacion.c.viaje_id == viaje_id, ubicacion.c.nombre == datos.nombre, ubicacion.c.direccion == datos.direccion,
            ubicacion.c.latitud == datos.latitud, ubicacion.c.longitud == datos.longitud))).one()
        return self._dominio(r)
