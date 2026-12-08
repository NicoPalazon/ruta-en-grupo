"""Cuerpos HTTP compartidos; la pertenencia del lugar se valida en aplicación."""
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from .http import Entrada, Salida


class DatosUbicacion(Entrada):
    nombre: str = Field(min_length=1, max_length=200)
    direccion: str | None = Field(default=None, max_length=300)
    latitud: float = Field(ge=-90, le=90)
    longitud: float = Field(ge=-180, le=180)


class UbicacionIn(Entrada):
    id: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")
    nombre: str | None = Field(default=None, min_length=1, max_length=200)
    direccion: str | None = Field(default=None, max_length=300)
    latitud: float | None = Field(default=None, ge=-90, le=90)
    longitud: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("id")
    @classmethod
    def id_canonico(cls, valor: str | None) -> str | None:
        return str(UUID(valor)) if valor else None

    @model_validator(mode="after")
    def referencia_o_datos(self):
        if not self.id and (self.nombre is None or self.latitud is None or self.longitud is None):
            raise ValueError("Indicá el id de un lugar del viaje o nombre y coordenadas")
        return self


class UbicacionSalida(Salida):
    """Lugar del viaje tal como lo devuelve la API (Decisiones, Planificación y Mapa lo comparten)."""

    id: str
    nombre: str
    direccion: str | None
    latitud: float
    longitud: float
