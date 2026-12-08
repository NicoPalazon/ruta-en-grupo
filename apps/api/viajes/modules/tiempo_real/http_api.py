"""Composición externa de Tiempo Real, HTTP y WebSocket."""

from .infrastructure.estado import RevocacionUbicaciones as revocacion_ubicaciones_para
from .infrastructure.estado import cambios_de_sesion, detener, iniciar, metricas
from .interface.ws import router

__all__ = ["router", "iniciar", "detener", "cambios_de_sesion", "revocacion_ubicaciones_para", "metricas"]
