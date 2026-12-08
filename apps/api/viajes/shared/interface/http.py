"""Piezas HTTP compartidas: modelos con alias camelCase y respuestas problem+json."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy.exc import IntegrityError

from ..domain.errores import DomainError

_log = logging.getLogger("http")

STATUS = {"VALIDACION": 422, "NO_ENCONTRADO": 404, "PROHIBIDO": 403, "CONFLICTO": 409, "NO_AUTENTICADO": 401, "DEMASIADOS_INTENTOS": 429}


class Entrada(BaseModel):
    """Base de los cuerpos de request: el JSON viaja en camelCase, Python usa snake_case."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, str_strip_whitespace=True, extra="ignore")


class Salida(BaseModel):
    """Base de las respuestas (`response_model`).

    FastAPI usa este modelo para tres cosas: filtrar la salida (solo sale lo declarado),
    validarla y documentarla en OpenAPI. Del OpenAPI se generan los tipos del front
    (`pnpm api:generar`), así que el modelo es el contrato entre FastAPI y Next.js.
    """

    # use_attribute_docstrings: el texto bajo un campo se publica como su descripción en OpenAPI.
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, use_attribute_docstrings=True)


class ErrorCampo(BaseModel):
    campo: str
    mensaje: str


class Problema(BaseModel):
    """Forma de todos los errores (RFC 7807, application/problem+json). Solo documenta: la arma `problema`."""

    model_config = ConfigDict(extra="allow")

    type: str = "about:blank"
    status: int
    title: str
    code: str
    errores: list[ErrorCampo] | None = None


# Se agrega a cada router en main.py: así el OpenAPI (y el cliente tipado) conoce la forma de los errores.
RESPUESTAS_DE_ERROR: dict[int | str, dict] = {"4XX": {"model": Problema, "description": "Error (problem+json)"}}


def problema(status: int, titulo: str, code: str, **extra: object) -> JSONResponse:
    return JSONResponse(
        {"type": "about:blank", "status": status, "title": titulo, "code": code, **extra},
        status_code=status,
        media_type="application/problem+json",
    )


def registrar_manejadores(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _dominio(_: Request, e: DomainError) -> JSONResponse:
        return problema(STATUS[e.tipo], e.mensaje, e.code, **e.detalle)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, e: RequestValidationError) -> JSONResponse:
        errores = [
            {"campo": ".".join(str(p) for p in err["loc"][1:]) or str(err["loc"][0]), "mensaje": err["msg"]}
            for err in e.errors()
        ]
        return problema(422, "La entrada no es válida", "ENTRADA_INVALIDA", errores=errores)

    @app.exception_handler(IntegrityError)
    async def _integridad(_: Request, e: IntegrityError) -> JSONResponse:
        if "FINANZAS_DISTRIBUCION_INVALIDA" in str(e.orig):
            return problema(422, "La distribución del gasto no coincide con el total", "FINANZAS_DISTRIBUCION_INVALIDA")
        return problema(409, "El recurso ya existe o entra en conflicto", "CONFLICTO_UNICIDAD")
