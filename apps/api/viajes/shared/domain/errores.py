"""Errores de dominio con código estable (CONTEXT.md §10).

El manejador HTTP los traduce a application/problem+json (RFC 7807) según su `tipo`.
"""

from __future__ import annotations

from typing import Any, Literal

TipoError = Literal["VALIDACION", "NO_ENCONTRADO", "PROHIBIDO", "CONFLICTO", "NO_AUTENTICADO", "DEMASIADOS_INTENTOS"]


class DomainError(Exception):
    def __init__(self, code: str, mensaje: str, tipo: TipoError = "VALIDACION", detalle: dict[str, Any] | None = None):
        super().__init__(mensaje)
        self.code = code
        self.mensaje = mensaje
        self.tipo = tipo
        self.detalle = detalle or {}


def invalido(code: str, mensaje: str, **detalle: Any) -> DomainError:
    return DomainError(code, mensaje, "VALIDACION", detalle)


def no_encontrado(code: str, mensaje: str) -> DomainError:
    return DomainError(code, mensaje, "NO_ENCONTRADO")


def prohibido(code: str, mensaje: str) -> DomainError:
    return DomainError(code, mensaje, "PROHIBIDO")


def conflicto(code: str, mensaje: str, **detalle: Any) -> DomainError:
    return DomainError(code, mensaje, "CONFLICTO", detalle)


def no_autenticado(code: str, mensaje: str) -> DomainError:
    return DomainError(code, mensaje, "NO_AUTENTICADO")


def demasiados_intentos(code: str, mensaje: str, **detalle: Any) -> DomainError:
    return DomainError(code, mensaje, "DEMASIADOS_INTENTOS", detalle)
