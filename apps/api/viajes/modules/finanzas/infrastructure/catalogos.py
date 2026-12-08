from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..application.catalogos import ClasificacionesRepositorio, MonedaRepositorio
from .tablas import categoria_gasto, moneda


class SqlMonedaRepositorio(MonedaRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def listar(self) -> list[dict]:
        rs = (await self.s.execute(select(moneda).order_by(moneda.c.codigo))).mappings().all()
        return [dict(r) for r in rs]

    async def existe(self, codigo: str) -> bool:
        return (await self.s.execute(select(moneda.c.codigo).where(moneda.c.codigo == codigo))).scalar_one_or_none() is not None


class SqlClasificacionesRepositorio(ClasificacionesRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def categorias(self) -> list[dict]:
        rs = (await self.s.execute(select(categoria_gasto).order_by(categoria_gasto.c.nombre))).mappings().all()
        return [dict(r) for r in rs]

    async def existe_categoria(self, codigo: str) -> bool:
        return (await self.s.execute(select(categoria_gasto.c.codigo).where(categoria_gasto.c.codigo == codigo))).scalar_one_or_none() is not None
