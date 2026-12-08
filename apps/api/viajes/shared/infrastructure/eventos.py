"""Bus de eventos de dominio en proceso.

Los casos de uso publican después del commit. El canal WebSocket de ubicación es independiente.
Evolución prevista (CONTEXT.md §9): Transactional Outbox + worker.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from ..application.puertos import PublicadorEventos, TipoEventoViaje
from ..domain.reloj import ahora

Suscriptor = Callable[[dict[str, Any]], Awaitable[None]]
_suscriptores: list[Suscriptor] = []
_log = logging.getLogger("eventos")


def suscribir(fn: Suscriptor) -> None:
    _suscriptores.append(fn)


class EventBus(PublicadorEventos):
    async def publicar(self, tipo: TipoEventoViaje, viaje_id: str, id: str | None = None) -> None:
        evento = {"tipo": tipo, "viajeId": viaje_id, "id": id, "ocurridoEn": ahora().isoformat()}
        for fn in list(_suscriptores):
            try:
                await fn(evento)
            except Exception:  # un consumidor caído no rompe el caso de uso
                _log.exception("Falló un suscriptor de eventos")


bus = EventBus()


def en_segundo_plano(coro: Awaitable[Any]) -> None:
    asyncio.ensure_future(coro)
