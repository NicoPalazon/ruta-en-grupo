"""Datos geográficos como objeto de valor; Planificación administra su identidad compartida."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .errores import invalido


@dataclass(frozen=True)
class Ubicacion:
    nombre: str
    direccion: str | None
    latitud: float
    longitud: float

    @staticmethod
    def crear(nombre: str, latitud: float, longitud: float, direccion: str | None = None) -> Ubicacion:
        if not (nombre or "").strip():
            raise invalido("UBICACION_INVALIDA", "La ubicación necesita un nombre")
        if not (-90 <= latitud <= 90 and -180 <= longitud <= 180):
            raise invalido("UBICACION_INVALIDA", "Coordenadas fuera de rango")
        return Ubicacion(nombre.strip(), direccion, latitud, longitud)

    @staticmethod
    def desde_dict(d: dict[str, Any] | None) -> Ubicacion | None:
        if not d:
            return None
        return Ubicacion.crear(d["nombre"], d["latitud"], d["longitud"], d.get("direccion"))

    def distancia_a(self, otra: Ubicacion) -> float:
        """Distancia en metros (haversine)."""
        r = 6_371_000
        rad = math.radians
        d_lat = rad(otra.latitud - self.latitud)
        d_lng = rad(otra.longitud - self.longitud)
        a = math.sin(d_lat / 2) ** 2 + math.cos(rad(self.latitud)) * math.cos(rad(otra.latitud)) * math.sin(d_lng / 2) ** 2
        return 2 * r * math.asin(math.sqrt(a))

    def es_cercana_a(self, otra: Ubicacion, max_metros: float) -> bool:
        return self.distancia_a(otra) <= max_metros

    def to_dict(self) -> dict[str, Any]:
        return {"nombre": self.nombre, "direccion": self.direccion, "latitud": self.latitud, "longitud": self.longitud}
