"""Simplificación compartida y un encuentro por actividad (acuerdo 14-11-2026).

Nicolás indicó no conservar los encuentros anteriores sin actividad. Se retiran
solo esos registros; no se eliminan actividades ni otros datos del viaje.
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("simplificacion_deudas",
        sa.Column("viaje_id", sa.UUID(as_uuid=False), primary_key=True),
        sa.Column("habilitada", sa.Boolean(), nullable=False), schema="finanzas")
    op.execute("DELETE FROM planificacion.punto_encuentro")
    op.add_column("punto_encuentro", sa.Column("actividad_id", sa.UUID(as_uuid=False), nullable=False), schema="planificacion")
    op.create_foreign_key("punto_encuentro_actividad_fk", "punto_encuentro", "actividad_planificada",
        ["actividad_id"], ["id"], source_schema="planificacion", referent_schema="planificacion", ondelete="CASCADE")
    op.create_unique_constraint("punto_encuentro_actividad_uq", "punto_encuentro", ["actividad_id"], schema="planificacion")


def downgrade() -> None:
    op.drop_constraint("punto_encuentro_actividad_uq", "punto_encuentro", schema="planificacion", type_="unique")
    op.drop_constraint("punto_encuentro_actividad_fk", "punto_encuentro", schema="planificacion", type_="foreignkey")
    op.drop_column("punto_encuentro", "actividad_id", schema="planificacion")
    op.drop_table("simplificacion_deudas", schema="finanzas")
