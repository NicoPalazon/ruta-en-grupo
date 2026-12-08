"""API-10 · Política de origen para escrituras HTTP y el handshake del WebSocket.

La sesión es una cookie (ADR 0017): el navegador la manda sola, también si otra página arma el pedido.
SameSite=Lax ya frena los POST de otro sitio; esto agrega una comprobación explícita del header Origin:

- Origin presente y que no es la web permitida (CORS_ORIGENES) ni la propia API → se rechaza.
- Sin Origin → se acepta: no es un navegador (tests, curl, el servidor de Next en un Server Component).
  Los navegadores actuales mandan Origin en los POST/PUT/PATCH/DELETE y en los WebSocket.
"""

from __future__ import annotations

from collections.abc import Iterable

from fastapi import FastAPI, Request
from starlette.responses import Response

METODOS_DE_ESCRITURA = {"POST", "PUT", "PATCH", "DELETE"}


def origen_permitido(origin: str | None, host: str | None, permitidos: Iterable[str], esquema: str = "http") -> bool:
    if not origin:
        return True
    origin = origin.rstrip("/")
    if origin in {o.rstrip("/") for o in permitidos}:
        return True
    # La propia API (por ejemplo, /api/docs en el puerto de FastAPI) es el mismo origen.
    return bool(host) and origin == f"{esquema}://{host}"


def registrar_control_de_origen(app: FastAPI, permitidos: list[str]) -> None:
    @app.middleware("http")
    async def _control_de_origen(request: Request, siguiente):
        if request.method in METODOS_DE_ESCRITURA:
            origen = request.headers.get("origin")
            sitio = request.headers.get("sec-fetch-site")
            permitido = origen_permitido(origen, request.headers.get("host"), permitidos, request.url.scheme)
            if not permitido or (not origen and sitio in {"cross-site", "same-site"}):
                from .http import problema
                return problema(403, "El pedido viene de un origen no permitido", "ORIGEN_NO_PERMITIDO")
        respuesta: Response = await siguiente(request)
        return respuesta
