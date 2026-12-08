from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Table, Text, false, func
from sqlalchemy.dialects.postgresql import UUID

from ....shared.infrastructure.db import metadata_de

metadata = metadata_de("identidad")

usuario = Table(
    "usuario",
    metadata,
    Column("id", UUID(as_uuid=False), primary_key=True),
    Column("nombre", Text, nullable=False),
    Column("email", Text, nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
    Column("email_verificado", Boolean, nullable=False, server_default=false()),
    Column("creado_en", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

dispositivo_recordado = Table(
    "dispositivo_recordado", metadata,
    Column("id", UUID(as_uuid=False), primary_key=True),
    Column("usuario_id", UUID(as_uuid=False), ForeignKey("identidad.usuario.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("vence_en", DateTime(timezone=True), nullable=False),
    Column("revocado_en", DateTime(timezone=True)),
    Column("rotado_en", DateTime(timezone=True)),
)

sesion_web = Table(
    "sesion_web", metadata,
    Column("id", UUID(as_uuid=False), primary_key=True),
    Column("usuario_id", UUID(as_uuid=False), ForeignKey("identidad.usuario.id", ondelete="CASCADE"), nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("dispositivo_id", UUID(as_uuid=False), ForeignKey("identidad.dispositivo_recordado.id", ondelete="SET NULL")),
    Column("creada_en", DateTime(timezone=True), nullable=False),
    Column("ultima_actividad_en", DateTime(timezone=True), nullable=False),
    Column("vence_inactividad_en", DateTime(timezone=True), nullable=False),
    Column("vence_absoluto_en", DateTime(timezone=True), nullable=False),
    Column("revocada_en", DateTime(timezone=True)),
    Column("reemplazada_por", UUID(as_uuid=False)),
)
Index("sesion_web_usuario_activo_uq", sesion_web.c.usuario_id, unique=True,
      postgresql_where=sesion_web.c.revocada_en.is_(None))

intento_activacion = Table(
    "intento_activacion", metadata,
    Column("id", UUID(as_uuid=False), primary_key=True),
    Column("usuario_id", UUID(as_uuid=False), ForeignKey("identidad.usuario.id", ondelete="CASCADE"), nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("sesion_previa_id", UUID(as_uuid=False), nullable=False),
    Column("dispositivo_id", UUID(as_uuid=False), ForeignKey("identidad.dispositivo_recordado.id", ondelete="CASCADE")),
    Column("dispositivo_hash", Text),
    Column("recordar", Boolean, nullable=False),
    Column("vence_en", DateTime(timezone=True), nullable=False, index=True),
)
