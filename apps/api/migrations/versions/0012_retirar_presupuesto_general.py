"""Retirar presupuesto general a pedido de Nicolás (ADR 0015)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("presupuesto_viaje", schema="finanzas")


def downgrade() -> None:
    # Reconstruye estructura, no los objetivos retirados por el usuario.
    op.create_table("presupuesto_viaje",
                    sa.Column("viaje_id", UUID(as_uuid=False), primary_key=True),
                    sa.Column("monto_objetivo", sa.BigInteger(), nullable=False),
                    sa.Column("moneda_base", sa.Text(), sa.ForeignKey("finanzas.moneda.codigo"), nullable=False),
                    schema="finanzas")
