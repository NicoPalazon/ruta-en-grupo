"""Entrada externa de Núcleo: router y dependencias HTTP/WS de membresía."""

from .interface.deps import configuracion_viaje, miembro_actual, miembros_query, miembros_query_para, organizador_actual
from .interface.rutas import router

__all__ = ["router", "miembro_actual", "miembros_query", "miembros_query_para", "organizador_actual", "configuracion_viaje"]
