from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    literal_column,
)
from sqlalchemy.dialects.postgresql import UUID

from ....shared.infrastructure.db import metadata_de

metadata = metadata_de("nucleo")
U = UUID(as_uuid=False)

lugar_mapa = Table(
    "lugar_mapa", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("nombre", Text, nullable=False),
    Column("pais", String(2), nullable=False),
    Column("region", Text),
    Column("latitud", Float(53), nullable=False),
    Column("longitud", Float(53), nullable=False),
    Column("poblacion", BigInteger, nullable=False),
    Column("nombre_busqueda", Text, nullable=False),
    Column("busqueda", Text, nullable=False),
)
Index("lugar_mapa_busqueda_idx", func.to_tsvector(literal_column("'simple'"), lugar_mapa.c.busqueda), postgresql_using="gin")

viaje = Table(
    "viaje", metadata,
    Column("id", U, primary_key=True),
    Column("nombre", Text, nullable=False),
    Column("descripcion", Text),
    Column("fecha_inicio", Date),
    Column("fecha_fin", Date),
    Column("moneda_base", Text, ForeignKey("finanzas.moneda.codigo"), nullable=False),
    Column("zona_horaria", Text, nullable=False),
    Column("estado", Text, nullable=False, server_default="ACTIVO"),
    Column("simplificacion_deudas", Boolean, nullable=False, server_default="false"),
    Column("lugar_inicial_mapa_id", Integer, ForeignKey("nucleo.lugar_mapa.id", name="viaje_lugar_inicial_mapa_fk")),
    Column("creado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

miembro_viaje = Table(
    "miembro_viaje", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, ForeignKey("nucleo.viaje.id", ondelete="CASCADE"), nullable=False),
    # Referencia por id a otro módulo (identidad): sin FK entre schemas. CONTEXT.md §11.
    Column("usuario_id", U, nullable=False),
    Column("rol", Text, nullable=False),
    Column("compartiendo_ubicacion", Boolean, nullable=False, server_default="false"),
    Column("consentimiento_generacion", BigInteger, nullable=False, server_default="0"),
    Column("estado", Text, nullable=False, server_default="ACTIVO"),
    Column("unido_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("viaje_id", "usuario_id", name="miembro_viaje_viaje_usuario_uq"),  # N2
    Index("miembro_viaje_usuario_idx", "usuario_id"),
)

invitacion = Table(
    "invitacion", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, ForeignKey("nucleo.viaje.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("email", Text, nullable=False, index=True),
    Column("token", Text, nullable=False, unique=True),
    Column("estado", Text, nullable=False),
    Column("fecha_envio", DateTime(timezone=True), nullable=False),
    Column("fecha_vencimiento", DateTime(timezone=True), nullable=False),
    Column("invitada_por_miembro_id", U, nullable=False),
)

enlace_invitacion = Table(
    "enlace_invitacion", metadata,
    Column("viaje_id", U, ForeignKey("nucleo.viaje.id", ondelete="CASCADE"), primary_key=True),
    Column("token", Text, nullable=False, unique=True),
    Column("creado_por_miembro_id", U, nullable=False),
    Column("vence_en", DateTime(timezone=True), nullable=False),
    Column("revocado", Boolean, nullable=False, server_default="false"),
)
