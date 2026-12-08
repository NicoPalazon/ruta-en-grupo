"""Actividades aprobadas aún sin programar.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    for columna in ('dia_id', 'hora_inicio', 'duracion_min'):
        op.alter_column('actividad_planificada', columna, nullable=True, schema='planificacion')


def downgrade():
    conexion = op.get_bind()
    pendientes = conexion.execute(sa.text('SELECT count(*) FROM planificacion.actividad_planificada WHERE dia_id IS NULL OR hora_inicio IS NULL OR duracion_min IS NULL')).scalar()
    if pendientes:
        raise RuntimeError('Programá las actividades pendientes antes de bajar la migración')
    for columna in ('dia_id', 'hora_inicio', 'duracion_min'):
        op.alter_column('actividad_planificada', columna, nullable=False, schema='planificacion')
