from datetime import UTC, datetime, timedelta

import pytest

from viajes.modules.nucleo.domain.enlace_invitacion import EnlaceInvitacion
from viajes.shared.domain.errores import DomainError


def test_enlace_compartido_vence_a_los_siete_dias_y_se_puede_revocar():
    ahora = datetime(2026, 11, 14, tzinfo=UTC)
    e = EnlaceInvitacion.crear("viaje", "organizador", ahora)
    assert e.vigente(ahora + timedelta(days=6))
    assert not e.vigente(ahora + timedelta(days=7))
    with pytest.raises(DomainError, match="venció o fue revocado"):
        e.asegurar_vigente(ahora + timedelta(days=7))
    e.revocado = True
    assert not e.vigente(ahora)


def test_otro_enlace_no_reutiliza_el_token_anterior():
    ahora = datetime.now(UTC)
    assert EnlaceInvitacion.crear("viaje", "org", ahora).token != EnlaceInvitacion.crear("viaje", "org", ahora).token
