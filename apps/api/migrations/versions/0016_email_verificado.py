"""Email verificado en la cuenta (API-06).

Las cuentas que ya existían se marcan como verificadas: son datos de desarrollo y demo creados antes
de que hubiera verificación. Las cuentas nuevas arrancan sin verificar.
"""
from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuario", sa.Column("email_verificado", sa.Boolean(), nullable=False, server_default=sa.false()),
                  schema="identidad")
    op.execute("UPDATE identidad.usuario SET email_verificado = true")


def downgrade() -> None:
    op.drop_column("usuario", "email_verificado", schema="identidad")
