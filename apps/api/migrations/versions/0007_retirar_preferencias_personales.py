"""Retirar disponibilidad y presupuesto máximo personal por decisión de producto.

Ver ADR 0012: quedaban desconectados del flujo y su objetivo no resultaba claro.
El presupuesto general del viaje sigue en Finanzas. Se eliminan únicamente las
filas de disponibilidad y los valores del límite personal; no se borran viajes.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.drop_table('disponibilidad', schema='nucleo')
    op.drop_column('miembro_viaje', 'presupuesto_personal_maximo', schema='nucleo')


def downgrade():
    # Restaura la estructura, no los datos retirados al aplicar upgrade.
    op.add_column('miembro_viaje', sa.Column('presupuesto_personal_maximo', sa.BigInteger(), nullable=True), schema='nucleo')
    op.create_table(
        'disponibilidad',
        sa.Column('id', postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column('miembro_id', postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column('desde', sa.Date(), nullable=False),
        sa.Column('hasta', sa.Date(), nullable=False),
        sa.Column('preferencia', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['miembro_id'], ['nucleo.miembro_viaje.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        schema='nucleo',
    )
    op.create_index('ix_nucleo_disponibilidad_miembro_id', 'disponibilidad', ['miembro_id'], schema='nucleo')
