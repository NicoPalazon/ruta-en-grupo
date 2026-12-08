"""Ubicaciones en Planificación y monedas en Finanzas (ADR 0014)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

LUGARES = (("decisiones", "propuesta", "propuesta_ubicacion_fk", "propuesta_ubicacion_idx"),
           ("planificacion", "actividad_planificada", "actividad_ubicacion_fk", "actividad_ubicacion_idx"),
           ("planificacion", "punto_encuentro", "punto_ubicacion_fk", "punto_ubicacion_idx"))
MONEDAS = (("ARS", "Peso argentino"), ("USD", "Dólar estadounidense"), ("EUR", "Euro"),
           ("BRL", "Real brasileño"), ("CLP", "Peso chileno"), ("UYU", "Peso uruguayo"))
REFERENCIAS_MONEDA = (("nucleo", "viaje", "moneda_base"), ("finanzas", "gasto", "moneda"),
                     ("finanzas", "liquidacion", "moneda"), ("finanzas", "presupuesto_viaje", "moneda_base"),
                     ("planificacion", "reserva", "moneda"))


def upgrade() -> None:
    bind = op.get_bind()
    for schema, tabla, _, _ in LUGARES:
        parcial = bind.execute(sa.text(f"""SELECT EXISTS (SELECT 1 FROM {schema}.{tabla}
            WHERE (ubic_nombre IS NULL OR latitud IS NULL OR longitud IS NULL)
            AND (ubic_nombre IS NOT NULL OR ubic_direccion IS NOT NULL OR latitud IS NOT NULL OR longitud IS NOT NULL))""")).scalar()
        if parcial:
            raise RuntimeError(f"0010: ubicación incompleta en {schema}.{tabla}; revisar antes de migrar")
    for schema, tabla, col in REFERENCIAS_MONEDA:
        invalida = bind.execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM {schema}.{tabla} WHERE NOT ({col}=ANY(:codigos)))"),
                                {"codigos": [c for c, _ in MONEDAS]}).scalar()
        if invalida:
            raise RuntimeError(f"0010: moneda desconocida en {schema}.{tabla}; revisar antes de migrar")

    moneda = op.create_table("moneda", sa.Column("codigo", sa.Text(), primary_key=True),
                             sa.Column("nombre", sa.Text(), nullable=False), schema="finanzas")
    op.bulk_insert(moneda, [{"codigo": c, "nombre": n} for c, n in MONEDAS])
    for schema, tabla, col in REFERENCIAS_MONEDA:
        op.create_foreign_key(f"{tabla}_{col}_fkey", tabla, "moneda", [col], ["codigo"], source_schema=schema, referent_schema="finanzas")

    op.create_table("ubicacion", sa.Column("id", UUID(as_uuid=False), primary_key=True),
                    sa.Column("viaje_id", UUID(as_uuid=False), nullable=False),
                    sa.Column("nombre", sa.Text(), nullable=False), sa.Column("direccion", sa.Text()),
                    sa.Column("latitud", sa.Float(), nullable=False), sa.Column("longitud", sa.Float(), nullable=False),
                    sa.ForeignKeyConstraint(["viaje_id"], ["nucleo.viaje.id"], name="ubicacion_viaje_id_fkey"),
                    sa.UniqueConstraint("viaje_id", "id", name="ubicacion_viaje_id_uq"),
                    sa.UniqueConstraint("viaje_id", "nombre", "direccion", "latitud", "longitud", name="ubicacion_datos_uq", postgresql_nulls_not_distinct=True),
                    sa.CheckConstraint("latitud BETWEEN -90 AND 90 AND longitud BETWEEN -180 AND 180", name="ubicacion_coordenadas_ck"),
                    sa.CheckConstraint("length(trim(nombre)) > 0", name="ubicacion_nombre_ck"), schema="planificacion")
    fuentes = " UNION ALL ".join(f"SELECT viaje_id,ubic_nombre,ubic_direccion,latitud,longitud FROM {s}.{t}" for s,t,_,_ in LUGARES)
    op.execute(f"""INSERT INTO planificacion.ubicacion (id,viaje_id,nombre,direccion,latitud,longitud)
        SELECT gen_random_uuid(),v.* FROM (SELECT DISTINCT viaje_id,ubic_nombre,ubic_direccion,latitud,longitud
            FROM ({fuentes}) originales WHERE ubic_nombre IS NOT NULL) v""")
    for schema, tabla, fk, indice in LUGARES:
        op.add_column(tabla, sa.Column("ubicacion_id", UUID(as_uuid=False)), schema=schema)
        op.execute(f"""UPDATE {schema}.{tabla} t SET ubicacion_id=u.id FROM planificacion.ubicacion u
            WHERE t.viaje_id=u.viaje_id AND t.ubic_nombre=u.nombre
            AND t.ubic_direccion IS NOT DISTINCT FROM u.direccion AND t.latitud=u.latitud AND t.longitud=u.longitud""")
        if tabla == "punto_encuentro":
            op.alter_column(tabla, "ubicacion_id", nullable=False, schema=schema)
        op.create_foreign_key(fk, tabla, "ubicacion", ["viaje_id", "ubicacion_id"], ["viaje_id", "id"],
                              source_schema=schema, referent_schema="planificacion")
        op.create_index(indice, tabla, ["viaje_id", "ubicacion_id"], schema=schema)
        for col in ("ubic_nombre", "ubic_direccion", "latitud", "longitud"):
            op.drop_column(tabla, col, schema=schema)


def downgrade() -> None:
    for schema, tabla, fk, indice in LUGARES:
        for col, tipo in (("ubic_nombre", sa.Text()), ("ubic_direccion", sa.Text()), ("latitud", sa.Float()), ("longitud", sa.Float())):
            op.add_column(tabla, sa.Column(col, tipo), schema=schema)
        op.execute(f"""UPDATE {schema}.{tabla} t SET ubic_nombre=u.nombre,ubic_direccion=u.direccion,
            latitud=u.latitud,longitud=u.longitud FROM planificacion.ubicacion u
            WHERE t.viaje_id=u.viaje_id AND t.ubicacion_id=u.id""")
        if tabla == "punto_encuentro":
            for col in ("ubic_nombre", "latitud", "longitud"):
                op.alter_column(tabla, col, nullable=False, schema=schema)
        op.drop_index(indice, table_name=tabla, schema=schema)
        op.drop_constraint(fk, tabla, schema=schema, type_="foreignkey")
        op.drop_column(tabla, "ubicacion_id", schema=schema)
    op.drop_table("ubicacion", schema="planificacion")
    for schema, tabla, col in REFERENCIAS_MONEDA:
        op.drop_constraint(f"{tabla}_{col}_fkey", tabla, schema=schema, type_="foreignkey")
    op.drop_table("moneda", schema="finanzas")
