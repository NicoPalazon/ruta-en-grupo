"""Enlace general reutilizable y revocable, separado de la invitación por email."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("enlace_invitacion",
        sa.Column("viaje_id", sa.UUID(as_uuid=False), primary_key=True),
        sa.Column("token", sa.Text(), nullable=False, unique=True),
        sa.Column("creado_por_miembro_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("vence_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revocado", sa.Boolean(), nullable=False, server_default="false"),
        sa.ForeignKeyConstraint(["viaje_id"], ["nucleo.viaje.id"], ondelete="CASCADE"), schema="nucleo")


def downgrade() -> None:
    op.drop_table("enlace_invitacion", schema="nucleo")
