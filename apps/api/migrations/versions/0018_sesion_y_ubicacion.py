"""Sesión opaca única y última posición GPS por integrante."""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid = sa.Uuid(as_uuid=False)
    fecha = sa.DateTime(timezone=True)
    op.create_table(
        "dispositivo_recordado",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("usuario_id", uuid, sa.ForeignKey("identidad.usuario.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("vence_en", fecha, nullable=False),
        sa.Column("revocado_en", fecha),
        sa.Column("rotado_en", fecha),
        schema="identidad",
    )
    op.create_index("ix_identidad_dispositivo_recordado_usuario_id", "dispositivo_recordado", ["usuario_id"], schema="identidad")
    op.create_table(
        "sesion_web",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("usuario_id", uuid, sa.ForeignKey("identidad.usuario.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("dispositivo_id", uuid, sa.ForeignKey("identidad.dispositivo_recordado.id", ondelete="SET NULL")),
        sa.Column("creada_en", fecha, nullable=False),
        sa.Column("ultima_actividad_en", fecha, nullable=False),
        sa.Column("vence_inactividad_en", fecha, nullable=False),
        sa.Column("vence_absoluto_en", fecha, nullable=False),
        sa.Column("revocada_en", fecha),
        sa.Column("reemplazada_por", uuid),
        schema="identidad",
    )
    op.create_index("sesion_web_usuario_activo_uq", "sesion_web", ["usuario_id"], unique=True,
                    postgresql_where=sa.text("revocada_en IS NULL"), schema="identidad")
    op.create_table(
        "intento_activacion",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("usuario_id", uuid, sa.ForeignKey("identidad.usuario.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("sesion_previa_id", uuid, nullable=False),
        sa.Column("dispositivo_id", uuid, sa.ForeignKey("identidad.dispositivo_recordado.id", ondelete="CASCADE")),
        sa.Column("dispositivo_hash", sa.Text()),
        sa.Column("recordar", sa.Boolean(), nullable=False),
        sa.Column("vence_en", fecha, nullable=False),
        schema="identidad",
    )
    op.create_index("ix_identidad_intento_activacion_vence_en", "intento_activacion", ["vence_en"], schema="identidad")
    op.add_column("miembro_viaje", sa.Column("consentimiento_generacion", sa.BigInteger(), nullable=False,
                                           server_default="0"), schema="nucleo")
    op.execute("CREATE SEQUENCE tiempo_real.process_epoch")
    op.create_table(
        "ultima_ubicacion",
        sa.Column("viaje_id", uuid, primary_key=True),
        sa.Column("miembro_id", uuid, primary_key=True),
        sa.Column("latitud", sa.Double(), nullable=False),
        sa.Column("longitud", sa.Double(), nullable=False),
        sa.Column("precision", sa.Double()),
        sa.Column("capturada_en", fecha, nullable=False),
        sa.Column("recibida_en", fecha, nullable=False),
        sa.Column("consentimiento_generacion", sa.BigInteger(), nullable=False),
        sa.Column("process_epoch", sa.BigInteger(), nullable=False),
        sa.Column("event_seq", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("latitud BETWEEN -90 AND 90", name="ultima_ubicacion_lat_ck"),
        sa.CheckConstraint("longitud BETWEEN -180 AND 180", name="ultima_ubicacion_lon_ck"),
        sa.CheckConstraint("precision BETWEEN 0 AND 100000", name="ultima_ubicacion_precision_ck"),
        schema="tiempo_real",
    )


def downgrade() -> None:
    op.drop_table("ultima_ubicacion", schema="tiempo_real")
    op.execute("DROP SEQUENCE tiempo_real.process_epoch")
    op.drop_column("miembro_viaje", "consentimiento_generacion", schema="nucleo")
    op.drop_table("intento_activacion", schema="identidad")
    op.drop_table("sesion_web", schema="identidad")
    op.drop_table("dispositivo_recordado", schema="identidad")
