"""Sí/No, selección única o múltiple y aplicación del resultado al cierre."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("encuesta", sa.Column("modo_respuesta", sa.Text(), nullable=False, server_default="UNICA"), schema="decisiones")
    op.add_column("encuesta", sa.Column("resultado_aplicado", sa.Boolean(), nullable=False, server_default="false"), schema="decisiones")
    op.add_column("opcion_encuesta", sa.Column("texto", sa.Text()), schema="decisiones")
    op.add_column("opcion_encuesta", sa.Column("es_rechazo", sa.Boolean(), nullable=False, server_default="false"), schema="decisiones")
    op.execute("UPDATE decisiones.encuesta e SET resultado_aplicado = true WHERE EXISTS (SELECT 1 FROM decisiones.decision d WHERE d.encuesta_id = e.id AND d.estado = 'CONFIRMADA')")
    op.drop_constraint("voto_encuesta_miembro_uq", "voto", schema="decisiones", type_="unique")
    op.create_unique_constraint("voto_encuesta_miembro_opcion_uq", "voto", ["encuesta_id", "miembro_id", "opcion_id"], schema="decisiones")


def downgrade() -> None:
    # No se descartan respuestas múltiples para volver al modelo de voto único.
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM decisiones.voto GROUP BY encuesta_id, miembro_id HAVING count(*) > 1)
      THEN RAISE EXCEPTION 'Hay respuestas múltiples: resolverlas antes de retroceder'; END IF; END $$""")
    op.drop_constraint("voto_encuesta_miembro_opcion_uq", "voto", schema="decisiones", type_="unique")
    op.create_unique_constraint("voto_encuesta_miembro_uq", "voto", ["encuesta_id", "miembro_id"], schema="decisiones")
    for tabla, columna in (("opcion_encuesta", "es_rechazo"), ("opcion_encuesta", "texto"), ("encuesta", "resultado_aplicado"), ("encuesta", "modo_respuesta")):
        op.drop_column(tabla, columna, schema="decisiones")
