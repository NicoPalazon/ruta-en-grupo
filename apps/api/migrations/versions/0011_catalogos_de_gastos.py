"""Catálogos de categorías y criterios; parámetros JSONB siguen en revisión."""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

CATEGORIAS = (("COMIDA", "Comida"), ("ALOJAMIENTO", "Alojamiento"), ("TRANSPORTE", "Transporte"),
              ("ACTIVIDAD", "Actividad"), ("COMPRAS", "Compras"), ("OTRO", "Otro"))
CRITERIOS = (("IGUALITARIA", "En partes iguales", True), ("POR_MONTO", "Por monto exacto", True),
             ("POR_PORCENTAJE", "Por porcentaje", True), ("POR_PARTES", "Por partes", False))


def upgrade() -> None:
    bind = op.get_bind()
    for col, datos in (("categoria", CATEGORIAS), ("criterio_tipo", CRITERIOS)):
        if bind.execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM finanzas.gasto WHERE NOT ({col}=ANY(:codigos)))"),
                        {"codigos": [d[0] for d in datos]}).scalar():
            raise RuntimeError(f"0011: {col} desconocido; revisar antes de migrar")
    categoria = op.create_table("categoria_gasto", sa.Column("codigo", sa.Text(), primary_key=True),
                                sa.Column("nombre", sa.Text(), nullable=False), schema="finanzas")
    criterio = op.create_table("criterio_division", sa.Column("codigo", sa.Text(), primary_key=True),
                               sa.Column("nombre", sa.Text(), nullable=False),
                               sa.Column("visible_formulario", sa.Boolean(), nullable=False), schema="finanzas")
    op.bulk_insert(categoria, [{"codigo": c, "nombre": n} for c,n in CATEGORIAS])
    op.bulk_insert(criterio, [{"codigo": c, "nombre": n, "visible_formulario": v} for c,n,v in CRITERIOS])
    op.create_foreign_key("gasto_categoria_fkey", "gasto", "categoria_gasto", ["categoria"], ["codigo"], source_schema="finanzas", referent_schema="finanzas")
    op.create_foreign_key("gasto_criterio_tipo_fkey", "gasto", "criterio_division", ["criterio_tipo"], ["codigo"], source_schema="finanzas", referent_schema="finanzas")


def downgrade() -> None:
    op.drop_constraint("gasto_categoria_fkey", "gasto", schema="finanzas", type_="foreignkey")
    op.drop_constraint("gasto_criterio_tipo_fkey", "gasto", schema="finanzas", type_="foreignkey")
    op.drop_table("criterio_division", schema="finanzas")
    op.drop_table("categoria_gasto", schema="finanzas")
