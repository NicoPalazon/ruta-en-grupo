"""Ayudas de persistencia compartidas por los repositorios de todos los módulos."""

from __future__ import annotations

from datetime import date

from sqlalchemy.dialects.postgresql import insert


def a_fecha(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def a_iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def upsert(tabla, fila: dict, claves: tuple[str, ...] = ("id",)):
    """INSERT ... ON CONFLICT DO UPDATE: los agregados se guardan enteros."""
    return insert(tabla).values(**fila).on_conflict_do_update(
        index_elements=list(claves), set_={k: v for k, v in fila.items() if k not in claves}
    )
