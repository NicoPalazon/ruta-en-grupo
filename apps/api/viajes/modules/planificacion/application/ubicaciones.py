"""Contrato de lugares y casos de uso del catálogo del viaje."""
from abc import ABC, abstractmethod

from ....shared.application.puertos import PublicadorEventos, UnidadDeTrabajo
from ....shared.domain.errores import invalido, no_encontrado
from ....shared.domain.ubicacion import Ubicacion
from ...nucleo.public_api import MiembroContexto
from ..domain.lugar import LugarDelViaje


class LugarRepositorio(ABC):
    @abstractmethod
    async def guardar(self, lugar: LugarDelViaje) -> None: ...

    @abstractmethod
    async def por_ids(self, viaje_id: str, ids: list[str]) -> list[LugarDelViaje]: ...

    @abstractmethod
    async def de_viaje(self, viaje_id: str) -> list[LugarDelViaje]: ...

    @abstractmethod
    async def obtener_o_crear(self, viaje_id: str, datos: Ubicacion) -> LugarDelViaje: ...


class UbicacionesDelViaje(ABC):
    @abstractmethod
    async def resolver(self, viaje_id: str, entrada: dict | None) -> str | None:
        """Valida referencia o prepara un lugar en la transacción del llamador."""
        ...

    @abstractmethod
    async def por_ids(self, viaje_id: str, ids: list[str]) -> dict[str, dict]: ...


class UbicacionesService(UbicacionesDelViaje):
    def __init__(self, lugares: LugarRepositorio, uow: UnidadDeTrabajo, bus: PublicadorEventos):
        self.lugares, self.uow, self.bus = lugares, uow, bus

    async def por_ids(self, viaje_id: str, ids: list[str]) -> dict[str, dict]:
        ids = list(set(ids))
        encontrados = {l.id: l.to_dict() for l in await self.lugares.por_ids(viaje_id, ids)}
        if len(encontrados) != len(ids):
            raise no_encontrado("PLANIFICACION_UBICACION_NO_ENCONTRADA", "Alguna ubicación no pertenece a este viaje")
        return encontrados

    async def resolver(self, viaje_id: str, entrada: dict | None) -> str | None:
        if entrada is None:
            return None
        if entrada.get("id"):
            await self.por_ids(viaje_id, [entrada["id"]])
            return entrada["id"]
        datos = Ubicacion.desde_dict(entrada)
        if datos is None:
            raise invalido("UBICACION_INVALIDA", "Indicá un lugar o su identificador")
        return (await self.lugares.obtener_o_crear(viaje_id, datos)).id

    async def listar(self, viaje_id: str) -> list[dict]:
        return [l.to_dict() for l in await self.lugares.de_viaje(viaje_id)]

    async def crear(self, ctx: MiembroContexto, entrada: dict) -> dict:
        id = await self.resolver(ctx.viaje_id, entrada)
        await self.uow.confirmar()
        await self.bus.publicar("ubicacion.cambiada", ctx.viaje_id, id)
        return (await self.por_ids(ctx.viaje_id, [id]))[id]

    async def corregir(self, ctx: MiembroContexto, id: str, entrada: dict) -> dict:
        await self.por_ids(ctx.viaje_id, [id])
        datos = Ubicacion.desde_dict(entrada)
        if datos is None:
            raise invalido("UBICACION_INVALIDA", "Indicá nombre y coordenadas")
        lugar = LugarDelViaje(id, ctx.viaje_id, datos)
        await self.lugares.guardar(lugar)
        await self.uow.confirmar()
        await self.bus.publicar("ubicacion.cambiada", ctx.viaje_id, id)
        return lugar.to_dict()
