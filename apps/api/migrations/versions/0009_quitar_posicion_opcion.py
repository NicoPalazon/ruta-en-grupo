"""Quitar posición de las respuestas, por pedido de Nicolás."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("opcion_encuesta_posicion_uq", "opcion_encuesta", schema="decisiones", type_="unique")
    op.drop_constraint("opcion_posicion_ck", "opcion_encuesta", schema="decisiones", type_="check")
    op.drop_column("opcion_encuesta", "posicion", schema="decisiones")
    # Conserva el acceso por encuesta que antes cubría la UNIQUE compuesta.
    op.create_index("opcion_encuesta_encuesta_idx", "opcion_encuesta", ["encuesta_id"], schema="decisiones")


def downgrade() -> None:
    # El orden eliminado no puede recuperarse: solo reconstruye posiciones técnicas.
    op.add_column("opcion_encuesta", sa.Column("posicion", sa.Integer()), schema="decisiones")
    op.execute("""UPDATE decisiones.opcion_encuesta o SET posicion=n.posicion FROM (
        SELECT id, row_number() OVER (PARTITION BY encuesta_id ORDER BY id)::integer AS posicion
        FROM decisiones.opcion_encuesta) n WHERE n.id=o.id""")
    op.alter_column("opcion_encuesta", "posicion", nullable=False, schema="decisiones")
    op.create_unique_constraint("opcion_encuesta_posicion_uq", "opcion_encuesta", ["encuesta_id", "posicion"], schema="decisiones")
    op.create_check_constraint("opcion_posicion_ck", "opcion_encuesta", "posicion > 0", schema="decisiones")
    op.drop_index("opcion_encuesta_encuesta_idx", table_name="opcion_encuesta", schema="decisiones")
