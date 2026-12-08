"""Última coordenada admitida para un integrante y su generación de consentimiento."""

from dataclasses import dataclass
from datetime import datetime

from ....shared.domain.errores import invalido

UMBRAL_VIGENCIA_S = 120
INTERVALO_MINIMO_S = 2.0


@dataclass(frozen=True)
class PosicionCompartida:
    viaje_id: str
    miembro_id: str
    usuario_id: str
    latitud: float
    longitud: float
    precision: float | None
    capturada_en: datetime
    recibida_en: datetime
    consentimiento_generacion: int
    process_epoch: int
    event_seq: int
    sesion_id: str = ""

    def __post_init__(self) -> None:
        if not (-90 <= self.latitud <= 90 and -180 <= self.longitud <= 180):
            raise invalido("TIEMPO_REAL_COORDENADAS_INVALIDAS", "Coordenadas fuera de rango")

    @property
    def version(self) -> dict:
        return {"epoch": self.process_epoch, "seq": self.event_seq}

    def esta_vigente(self, ahora: datetime) -> bool:
        return (ahora - self.recibida_en).total_seconds() < UMBRAL_VIGENCIA_S

    def to_dict(self) -> dict:
        return {
            "miembroId": self.miembro_id, "lat": self.latitud, "lon": self.longitud,
            "precisionMetros": self.precision, "capturadaEn": self.capturada_en.isoformat(),
            "recibidaEn": self.recibida_en.isoformat(), "version": self.version,
            "consentimientoGeneracion": self.consentimiento_generacion,
        }
