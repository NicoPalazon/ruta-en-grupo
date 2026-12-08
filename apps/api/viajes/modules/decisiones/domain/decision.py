"""Decision: resultado confirmado. Reabrir no borra encuesta ni votos (D4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ....shared.domain.errores import conflicto, invalido
from ....shared.domain.ids import uuid7


@dataclass
class Decision:
    id: str
    viaje_id: str
    encuesta_id: str | None
    propuesta_id: str
    asunto: str
    observacion: str | None
    fecha_tomada: datetime
    estado: Literal["CONFIRMADA", "REABIERTA", "ANULADA"]
    tomada_por_miembro_id: str

    @staticmethod
    def confirmar(viaje_id: str, encuesta_id: str, propuesta_id: str, asunto: str,
                  por_miembro_id: str, ahora: datetime, observacion: str | None = None) -> Decision:
        """Registra la aprobación validada por el caso de uso; no modifica otros agregados."""
        if not encuesta_id:
            raise invalido("DECISIONES_VOTACION_REQUERIDA", "La propuesta se aprueba mediante una votación")
        if not asunto.strip():
            raise invalido("DECISIONES_ASUNTO_REQUERIDO", "La decisión necesita un asunto")
        return Decision(uuid7(), viaje_id, encuesta_id, propuesta_id, asunto.strip(),
                        observacion, ahora, "CONFIRMADA", por_miembro_id)

    @property
    def vigente(self) -> bool:
        return self.estado == "CONFIRMADA"

    def reabrir(self) -> None:
        if not self.vigente:
            raise conflicto("DECISIONES_DECISION_NO_VIGENTE", "La decisión no está vigente")
        self.estado = "REABIERTA"

    def anular(self) -> None:
        if not self.vigente:
            raise conflicto("DECISIONES_DECISION_NO_VIGENTE", "La decisión no está vigente")
        self.estado = "ANULADA"
