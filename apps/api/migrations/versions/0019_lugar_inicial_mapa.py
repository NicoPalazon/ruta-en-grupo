"""Catálogo de ciudades e inicio del mapa por viaje (WEB-09)."""
import gzip
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lugar_mapa",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("pais", sa.String(2), nullable=False),
        sa.Column("region", sa.Text()),
        sa.Column("latitud", sa.Float(53), nullable=False),
        sa.Column("longitud", sa.Float(53), nullable=False),
        sa.Column("poblacion", sa.BigInteger(), nullable=False),
        sa.Column("nombre_busqueda", sa.Text(), nullable=False),
        sa.Column("busqueda", sa.Text(), nullable=False),
        schema="nucleo",
    )
    datos = Path(__file__).resolve().parents[1] / "datos" / "geonames-cities1000-0019.csv.gz"
    with gzip.open(datos, "rt", encoding="utf-8", newline="") as filas:
        with op.get_bind().connection.driver_connection.cursor() as cursor:
            cursor.copy_expert(
                "COPY nucleo.lugar_mapa (id, nombre, pais, region, latitud, longitud, poblacion, nombre_busqueda, busqueda) "
                "FROM STDIN WITH (FORMAT CSV)",
                filas,
            )
    op.execute("CREATE INDEX lugar_mapa_busqueda_idx ON nucleo.lugar_mapa USING gin (to_tsvector('simple', busqueda))")
    op.execute("ANALYZE nucleo.lugar_mapa")
    op.add_column(
        "viaje",
        sa.Column("lugar_inicial_mapa_id", sa.Integer(),
                  sa.ForeignKey("nucleo.lugar_mapa.id", name="viaje_lugar_inicial_mapa_fk")),
        schema="nucleo",
    )


def downgrade() -> None:
    op.drop_column("viaje", "lugar_inicial_mapa_id", schema="nucleo")
    op.drop_table("lugar_mapa", schema="nucleo")
