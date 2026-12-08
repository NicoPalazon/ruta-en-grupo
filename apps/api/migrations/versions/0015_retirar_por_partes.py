"""Retirar Por partes y la metadata de visibilidad (ADR 0016)."""
from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE finanzas.gasto, finanzas.parametro_reparto, finanzas.criterio_division IN ACCESS EXCLUSIVE MODE")
    # Los importes ya calculados son la entrada de Por monto. No recalcularlos.
    op.execute("""DELETE FROM finanzas.parametro_reparto p USING finanzas.gasto g
        WHERE p.gasto_id=g.id AND g.criterio_tipo='POR_PARTES'""")
    op.execute("UPDATE finanzas.gasto SET criterio_tipo='POR_MONTO' WHERE criterio_tipo='POR_PARTES'")
    op.execute("DELETE FROM finanzas.criterio_division WHERE codigo='POR_PARTES'")
    op.execute("SET CONSTRAINTS ALL IMMEDIATE")
    op.drop_column("criterio_division", "visible_formulario", schema="finanzas")
    op.execute("SET CONSTRAINTS ALL DEFERRED")


def downgrade() -> None:
    op.add_column("criterio_division", sa.Column("visible_formulario", sa.Boolean(), nullable=False,
                                               server_default=sa.true()), schema="finanzas")
    op.execute("""INSERT INTO finanzas.criterio_division (codigo,nombre,visible_formulario)
        VALUES ('POR_PARTES','Por partes',false)""")
    # Los pesos retirados no son recuperables; los gastos convertidos siguen Por monto.
