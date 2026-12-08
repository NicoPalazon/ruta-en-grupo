"""Entrada HTTP de Planificación y composición de su consulta pública."""

from .interface.deps import planificacion_query, ubicaciones_service
from .interface.rutas import router

__all__ = ["router", "planificacion_query", "ubicaciones_service", "actividades_desde_resultados"]

from .interface.deps import actividades_desde_resultados
