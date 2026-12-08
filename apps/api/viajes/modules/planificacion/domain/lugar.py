"""Ubicación con identidad del viaje; sus coordenadas son un objeto de valor."""
from dataclasses import dataclass

from ....shared.domain.ids import uuid7
from ....shared.domain.ubicacion import Ubicacion


@dataclass
class LugarDelViaje:
    id: str
    viaje_id: str
    datos: Ubicacion

    @staticmethod
    def crear(viaje_id: str, datos: Ubicacion) -> "LugarDelViaje":
        return LugarDelViaje(uuid7(), viaje_id, datos)

    def corregir(self, datos: Ubicacion) -> None:
        self.datos = datos

    def to_dict(self) -> dict:
        return {"id": self.id, **self.datos.to_dict()}
