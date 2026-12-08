"""Schema técnico transversal: idempotencia de escrituras (CONTEXT.md §10)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import Column, DateTime, PrimaryKeyConstraint, Table, Text, func, select
from sqlalchemy.dialects.postgresql import JSONB, UUID, insert
from sqlalchemy.ext.asyncio import AsyncSession

from .db import metadata_de

metadata = metadata_de("plataforma")

idempotencia = Table(
    "idempotencia",
    metadata,
    Column("clave", Text, nullable=False),
    Column("usuario_id", UUID(as_uuid=False), nullable=False),
    Column("respuesta", JSONB, nullable=False),
    Column("creada_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    PrimaryKeyConstraint("clave", "usuario_id"),
)


async def con_idempotencia[T](s: AsyncSession, clave: str | None, usuario_id: str, fn: Callable[[], Awaitable[T]]) -> T:
    """Idempotency-Key: si la misma clave ya se procesó para el usuario, devuelve la respuesta guardada."""
    if not clave:
        return await fn()
    previa = (await s.execute(select(idempotencia.c.respuesta).where(idempotencia.c.clave == clave, idempotencia.c.usuario_id == usuario_id))).scalar()
    if previa is not None:
        return previa  # type: ignore[return-value]
    resultado: Any = await fn()
    await s.execute(insert(idempotencia).values(clave=clave, usuario_id=usuario_id, respuesta=resultado).on_conflict_do_nothing())
    await s.commit()
    return resultado
