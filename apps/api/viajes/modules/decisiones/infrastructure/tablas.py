from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint, Index, Table, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from ....shared.infrastructure.db import metadata_de

metadata = metadata_de("decisiones")
U = UUID(as_uuid=False)

# Single table inheritance: `tipo` discrimina el subtipo y `datos` guarda lo propio de cada uno.
propuesta = Table(
    "propuesta", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False),
    Column("autor_miembro_id", U, nullable=False),
    Column("tipo", Text, nullable=False),
    Column("titulo", Text, nullable=False),
    Column("descripcion", Text),
    Column("enlace_referencia", Text),
    Column("costo_estimado", BigInteger),
    Column("datos", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("estado", Text, nullable=False),
    Column("ubicacion_id", U),
    ForeignKeyConstraint(["viaje_id", "ubicacion_id"], ["planificacion.ubicacion.viaje_id", "planificacion.ubicacion.id"], name="propuesta_ubicacion_fk"),
    Index("propuesta_ubicacion_idx", "viaje_id", "ubicacion_id"),
    Column("fecha_creacion", DateTime(timezone=True), nullable=False),
    Index("propuesta_viaje_idx", "viaje_id", "estado"),
)

encuesta = Table(
    "encuesta", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False),
    Column("pregunta", Text, nullable=False),
    Column("fecha_cierre", DateTime(timezone=True)),
    Column("estado", Text, nullable=False),
    Column("opcion_ganadora_id", U),
    Column("creada_por_miembro_id", U, nullable=False),
    Column("creada_en", DateTime(timezone=True), nullable=False),
    Column("cerrada_en", DateTime(timezone=True)),
    Column("modo_respuesta", Text, nullable=False, server_default="UNICA"),
    Column("resultado_aplicado", Boolean, nullable=False, server_default="false"),
    CheckConstraint("estado IN ('ABIERTA', 'EMPATADA', 'CERRADA')", name="encuesta_estado_ck"),
    CheckConstraint("modo_respuesta IN ('UNICA', 'MULTIPLE')", name="encuesta_modo_ck"),
    CheckConstraint("(estado = 'CERRADA') = (opcion_ganadora_id IS NOT NULL)", name="encuesta_ganadora_ck"),
    CheckConstraint("NOT resultado_aplicado OR estado = 'CERRADA'", name="encuesta_aplicacion_ck"),
    Index("encuesta_viaje_idx", "viaje_id", "estado"),
)

opcion_encuesta = Table(
    "opcion_encuesta", metadata,
    Column("id", U, primary_key=True),
    Column("encuesta_id", U, ForeignKey("decisiones.encuesta.id", ondelete="CASCADE"), nullable=False),
    Column("propuesta_id", U, ForeignKey("decisiones.propuesta.id"), nullable=False),
    Column("texto", Text),
    Column("efecto", Text, nullable=False, server_default="APROBAR"),
    Index("opcion_encuesta_encuesta_idx", "encuesta_id"),
    CheckConstraint("efecto IN ('APROBAR', 'RECHAZAR')", name="opcion_efecto_ck"),
)

voto = Table(
    "voto", metadata,
    Column("id", U, primary_key=True),
    Column("opcion_id", U, ForeignKey("decisiones.opcion_encuesta.id", ondelete="CASCADE"), nullable=False),
    Column("miembro_id", U, nullable=False),
    Column("fecha_hora", DateTime(timezone=True), nullable=False),
    UniqueConstraint("opcion_id", "miembro_id", name="voto_opcion_miembro_uq"),
)

decision = Table(
    "decision", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False, index=True),
    Column("encuesta_id", U, ForeignKey("decisiones.encuesta.id")),
    Column("propuesta_id", U, ForeignKey("decisiones.propuesta.id"), nullable=False),
    Column("asunto", Text, nullable=False),
    Column("observacion", Text),
    Column("fecha_tomada", DateTime(timezone=True), nullable=False),
    Column("estado", Text, nullable=False),
    Column("tomada_por_miembro_id", U, nullable=False),
    # D4: una sola decisión vigente por propuesta.
    Index("decision_vigente_por_propuesta_uq", "propuesta_id", unique=True, postgresql_where=text("estado = 'CONFIRMADA'")),
)

comentario = Table(
    "comentario", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False),
    Column("objetivo_tipo", Text, nullable=False),
    Column("objetivo_id", U, nullable=False),
    Column("autor_miembro_id", U, nullable=False),
    Column("texto", Text, nullable=False),
    Column("fecha_hora", DateTime(timezone=True), nullable=False),
    Column("editado_en", DateTime(timezone=True)),
    Column("eliminado", Boolean, nullable=False, server_default="false"),
    Index("comentario_objetivo_idx", "viaje_id", "objetivo_tipo", "objetivo_id"),
)
