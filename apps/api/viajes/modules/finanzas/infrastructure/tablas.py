from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from ....shared.infrastructure.db import metadata_de

metadata = metadata_de("finanzas")
U = UUID(as_uuid=False)

moneda = Table(
    "moneda", metadata,
    Column("codigo", Text, primary_key=True),
    Column("nombre", Text, nullable=False),
)

categoria_gasto = Table(
    "categoria_gasto", metadata,
    Column("codigo", Text, primary_key=True),
    Column("nombre", Text, nullable=False),
)

gasto = Table(
    "gasto", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False),
    Column("concepto", Text, nullable=False),
    Column("fecha", Date, nullable=False),
    Column("monto_total", BigInteger, nullable=False),
    Column("moneda", Text, ForeignKey("finanzas.moneda.codigo"), nullable=False),
    Column("categoria", Text, ForeignKey("finanzas.categoria_gasto.codigo"), nullable=False),
    Column("actividad_id", U),
    Column("registrado_por_miembro_id", U, nullable=False),
    Column("creado_en", DateTime(timezone=True), nullable=False),
    Column("eliminado", Boolean, nullable=False, server_default="false"),
    Index("gasto_viaje_idx", "viaje_id", "fecha"),
)

division_gasto = Table(
    "division_gasto", metadata,
    Column("id", U, primary_key=True),
    Column("gasto_id", U, ForeignKey("finanzas.gasto.id", ondelete="CASCADE"), nullable=False, unique=True),
    Column("tipo", Text, nullable=False),
    CheckConstraint("tipo IN ('IGUALITARIA','POR_MONTO','POR_PORCENTAJE')", name="division_tipo_ck"),
)

aporte_gasto = Table(
    "aporte_gasto", metadata,
    Column("gasto_id", U, ForeignKey("finanzas.gasto.id", ondelete="CASCADE"), primary_key=True),
    Column("miembro_id", U, ForeignKey("nucleo.miembro_viaje.id"), primary_key=True),
    Column("monto_pagado", BigInteger, nullable=False),
    CheckConstraint("monto_pagado > 0", name="aporte_monto_ck"),
)

parte_gasto = Table(
    "parte_gasto", metadata,
    Column("id", U, primary_key=True),
    Column("division_id", U, ForeignKey("finanzas.division_gasto.id", ondelete="CASCADE"), nullable=False),
    Column("miembro_id", U, ForeignKey("nucleo.miembro_viaje.id"), nullable=False),
    Column("monto_asignado", BigInteger, nullable=False),
    UniqueConstraint("division_id", "miembro_id", name="parte_gasto_division_miembro_uq"),
    CheckConstraint("monto_asignado >= 0", name="parte_gasto_monto_ck"),
    Index("parte_gasto_miembro_idx", "miembro_id"),
)

porcentaje_de_division = Table(
    "porcentaje_de_division", metadata,
    Column("division_id", U, primary_key=True),
    Column("miembro_id", U, primary_key=True),
    Column("porcentaje", Numeric(), nullable=False),
    ForeignKeyConstraint(["division_id", "miembro_id"], ["finanzas.parte_gasto.division_id", "finanzas.parte_gasto.miembro_id"],
                         name="porcentaje_de_division_parte_fk", ondelete="CASCADE"),
    CheckConstraint("porcentaje BETWEEN 0 AND 100", name="porcentaje_de_division_valor_ck"),
)

liquidacion = Table(
    "liquidacion", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False, index=True),
    Column("deudor_id", U, nullable=False),
    Column("acreedor_id", U, nullable=False),
    Column("monto", BigInteger, nullable=False),
    Column("moneda", Text, ForeignKey("finanzas.moneda.codigo"), nullable=False),
    Column("fecha", Date, nullable=False),
    Column("estado", Text, nullable=False),
    Column("registrada_por_miembro_id", U, nullable=False),
)
