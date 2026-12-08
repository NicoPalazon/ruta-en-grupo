"""Entrada de aplicación del catálogo; no requiere el servicio completo de gastos."""
from abc import ABC, abstractmethod

from ....shared.domain.errores import invalido


class MonedaRepositorio(ABC):
    @abstractmethod
    async def listar(self) -> list[dict]: ...

    @abstractmethod
    async def existe(self, codigo: str) -> bool: ...


class MonedasDelSistema(ABC):
    @abstractmethod
    async def listar(self) -> list[dict]: ...

    @abstractmethod
    async def validar(self, codigo: str) -> None: ...


class MonedasService(MonedasDelSistema):
    def __init__(self, monedas: MonedaRepositorio):
        self.monedas = monedas

    async def listar(self) -> list[dict]:
        return await self.monedas.listar()

    async def validar(self, codigo: str) -> None:
        if not await self.monedas.existe(codigo):
            raise invalido("FINANZAS_MONEDA_INVALIDA", "Elegí una moneda del catálogo")


class ClasificacionesRepositorio(ABC):
    @abstractmethod
    async def categorias(self) -> list[dict]: ...

    @abstractmethod
    async def existe_categoria(self, codigo: str) -> bool: ...


TIPOS_DIVISION = {
    "IGUALITARIA": "En partes iguales",
    "POR_MONTO": "Por monto exacto",
    "POR_PORCENTAJE": "Por porcentaje",
}


class ClasificacionesService:
    def __init__(self, repositorio: ClasificacionesRepositorio):
        self.repositorio = repositorio

    async def categorias(self) -> list[dict]:
        return await self.repositorio.categorias()

    async def criterios(self) -> list[dict]:
        return [{"codigo": codigo, "nombre": nombre} for codigo, nombre in TIPOS_DIVISION.items()]

    async def validar_categoria(self, categoria: str) -> None:
        if not await self.repositorio.existe_categoria(categoria):
            raise invalido("FINANZAS_CATEGORIA_INVALIDA", "Elegí una categoría del catálogo")

    async def validar(self, categoria: str, criterio: str) -> None:
        await self.validar_categoria(categoria)
        if criterio not in TIPOS_DIVISION:
            raise invalido("FINANZAS_CRITERIO_INVALIDO", "Elegí un criterio del catálogo")
