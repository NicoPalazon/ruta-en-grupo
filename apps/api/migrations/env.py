"""Alembic: un schema de Postgres por módulo (CONTEXT.md §11)."""

from alembic import context
from sqlalchemy import MetaData, create_engine, text

from viajes.modules.decisiones.infrastructure.tablas import metadata as decisiones
from viajes.modules.finanzas.infrastructure.tablas import metadata as finanzas
from viajes.modules.identidad.infrastructure.tablas import metadata as identidad
from viajes.modules.nucleo.infrastructure.tablas import metadata as nucleo
from viajes.modules.planificacion.infrastructure.tablas import metadata as planificacion
from viajes.modules.tiempo_real.infrastructure.tablas import metadata as tiempo_real
from viajes.shared.infrastructure.config import config
from viajes.shared.infrastructure.plataforma import metadata as plataforma

METADATOS = [plataforma, identidad, nucleo, decisiones, planificacion, finanzas, tiempo_real]
SCHEMAS = [m.schema for m in METADATOS]
# Composición solo de metadatos para DDL/autogenerate: resuelve FKs entre schemas
# sin que los repositorios importen tablas de otros módulos.
DDL = MetaData()
for modulo in METADATOS:
    for tabla in modulo.tables.values():
        tabla.to_metadata(DDL)



def url_sincronica() -> str:
    return config().database_url.replace("+asyncpg", "+psycopg2")


def run_migrations_online() -> None:
    engine = create_engine(url_sincronica())
    with engine.connect() as conn:
        for s in SCHEMAS:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{s}"'))
        conn.commit()
        context.configure(connection=conn, target_metadata=DDL, include_schemas=True,
                          version_table_schema="plataforma",
                          include_name=lambda name, type_, _: type_ != "schema" or name in SCHEMAS)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
