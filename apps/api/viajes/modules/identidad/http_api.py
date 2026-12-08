"""Entrada externa de Identidad: router, autenticación y composición de consultas."""

from .interface.deps import cookie_sesion, usuario_actual, usuarios_query, usuarios_query_para, verificar_sesion
from .interface.rutas import router

__all__ = ["cookie_sesion", "router", "usuario_actual", "usuarios_query", "usuarios_query_para", "verificar_sesion"]
