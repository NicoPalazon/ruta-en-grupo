"""Entrada HTTP de Decisiones y composición de su consulta pública."""

from .interface.deps import decisiones_query
from .interface.rutas import router

__all__ = ["router", "decisiones_query"]
