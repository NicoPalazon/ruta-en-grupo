"""Acceso compartible al viaje; no es una invitación individual ni se consume al usarlo."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from ....shared.domain.errores import conflicto
from ....shared.domain.ids import token_seguro


@dataclass
class EnlaceInvitacion:
    viaje_id: str
    token: str
    creado_por_miembro_id: str
    vence_en: datetime
    revocado: bool = False

    @staticmethod
    def crear(viaje_id: str, por: str, ahora: datetime) -> "EnlaceInvitacion":
        return EnlaceInvitacion(viaje_id, token_seguro(), por, ahora + timedelta(days=7))

    def vigente(self, ahora: datetime) -> bool:
        return not self.revocado and ahora < self.vence_en

    def asegurar_vigente(self, ahora: datetime) -> None:
        if not self.vigente(ahora):
            raise conflicto("NUCLEO_ENLACE_NO_VIGENTE", "El enlace venció o fue revocado. Pedile uno nuevo al organizador")

    def to_dict(self, ahora: datetime) -> dict:
        return {"token": self.token, "fechaVencimiento": self.vence_en.isoformat(),
                "vigente": self.vigente(ahora), "revocado": self.revocado}
