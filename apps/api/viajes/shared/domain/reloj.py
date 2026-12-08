"""Reloj inyectable para que el dominio sea testeable (vencimientos, cierres de encuestas)."""

from datetime import UTC, datetime


def ahora() -> datetime:
    return datetime.now(UTC)


def hoy_iso(d: datetime | None = None) -> str:
    return (d or ahora()).date().isoformat()
