"""Preferencia de simplificación en Viaje, conservando su valor (ADR 0015)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("""SELECT EXISTS (SELECT 1 FROM finanzas.simplificacion_deudas s
        LEFT JOIN nucleo.viaje v ON v.id=s.viaje_id WHERE v.id IS NULL)""")).scalar():
        raise RuntimeError("0013: configuración sin viaje; revisar antes de migrar")
    op.add_column("viaje", sa.Column("simplificacion_deudas", sa.Boolean(), nullable=False,
                                   server_default=sa.false()), schema="nucleo")
    op.execute("""UPDATE nucleo.viaje v SET simplificacion_deudas=s.habilitada
        FROM finanzas.simplificacion_deudas s WHERE s.viaje_id=v.id""")
    op.drop_table("simplificacion_deudas", schema="finanzas")


def downgrade() -> None:
    op.create_table("simplificacion_deudas",
                    sa.Column("viaje_id", UUID(as_uuid=False), primary_key=True),
                    sa.Column("habilitada", sa.Boolean(), nullable=False), schema="finanzas")
    op.execute("""INSERT INTO finanzas.simplificacion_deudas (viaje_id,habilitada)
        SELECT id,simplificacion_deudas FROM nucleo.viaje""")
    op.drop_column("viaje", "simplificacion_deudas", schema="nucleo")
