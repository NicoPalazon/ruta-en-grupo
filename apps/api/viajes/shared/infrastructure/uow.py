"""Unidad de trabajo: confirma la transacción del request. Los eventos se publican después del commit."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..application.puertos import UnidadDeTrabajo
from .db import sesion


class SqlUnidadDeTrabajo(UnidadDeTrabajo):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def confirmar(self) -> None:
        await self.s.commit()


def unidad_de_trabajo(s: AsyncSession = Depends(sesion)) -> SqlUnidadDeTrabajo:
    return SqlUnidadDeTrabajo(s)
