"""Modelo de respuesta (`response_model`) del mapa del viaje (ADR 0018).

La respuesta sigue GeoJSON (RFC 7946): una `FeatureCollection` de puntos que MapLibre dibuja
sin transformar. Coordenadas en orden GeoJSON: [longitud, latitud]. `recorridos` es una
extensión propia: las actividades de cada día unidas en orden.
"""

from __future__ import annotations

from typing import Literal

from ....shared.interface.http import Salida

Coordenada = tuple[float, float]
"""[longitud, latitud], como pide GeoJSON."""


class GeometriaPunto(Salida):
    type: Literal["Point"]
    coordinates: Coordenada


class PropiedadesLugar(Salida):
    capa: Literal["ACTIVIDAD", "PROPUESTA", "ALOJAMIENTO", "PUNTO_ENCUENTRO"]
    estado: Literal["PROPUESTO", "CONFIRMADO"]
    titulo: str
    subtitulo: str | None
    ref_id: str
    """Id de la actividad, propuesta o punto de encuentro al que lleva el marcador."""
    lugar: str


class LugarEnMapa(Salida):
    type: Literal["Feature"]
    id: str
    geometry: GeometriaPunto
    properties: PropiedadesLugar


class Recorrido(Salida):
    fecha: str
    coordenadas: list[Coordenada]


class MapaSalida(Salida):
    type: Literal["FeatureCollection"]
    features: list[LugarEnMapa]
    recorridos: list[Recorrido]
