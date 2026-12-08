"""Catálogo de lugares para elegir el centro inicial del mapa."""
from __future__ import annotations

from sqlalchemy import case, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..application.lugares_mapa import normalizar_busqueda
from ..application.puertos import CatalogoLugaresMapa
from .tablas import lugar_mapa


class SqlCatalogoLugaresMapa(CatalogoLugaresMapa):
    def __init__(self, s: AsyncSession):
        self.s = s

    @staticmethod
    def _vista(fila) -> dict:
        return {k: fila[k] for k in ("id", "nombre", "pais", "region", "latitud", "longitud")}

    async def por_id(self, id: int) -> dict | None:
        fila = (await self.s.execute(select(lugar_mapa).where(lugar_mapa.c.id == id))).mappings().first()
        return self._vista(fila) if fila else None

    async def buscar(self, texto: str) -> list[dict]:
        frase = normalizar_busqueda(texto)
        if len(frase) < 2:
            return []
        simple = literal_column("'simple'")
        palabras = frase.split()
        consulta = func.to_tsquery(simple, " & ".join(f"{palabra}:*" for palabra in palabras))
        exacta = func.to_tsquery(simple, " & ".join(palabras))
        ciudad = lugar_mapa.c.nombre_busqueda
        nombre = func.to_tsvector(simple, ciudad)
        prioridad = case(
            (ciudad == frase, 0),
            (nombre.bool_op("@@")(exacta), 1),
            (nombre.bool_op("@@")(consulta), 2),
            else_=3,
        )
        stmt = (
            select(lugar_mapa)
            .where(func.to_tsvector(simple, lugar_mapa.c.busqueda).bool_op("@@")(consulta))
            .order_by(prioridad, lugar_mapa.c.poblacion.desc(), lugar_mapa.c.nombre, lugar_mapa.c.id)
            .limit(8)
        )
        return [self._vista(fila) for fila in (await self.s.execute(stmt)).mappings()]
