"""Parámetros relacionados con partes e integrantes; sin JSONB (ADR 0015)."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import math

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def _fallo(mensaje):
    raise RuntimeError("0014: " + mensaje + "; revisar antes de migrar")


def _validar_anteriores(bind):
    # No importar el dominio vigente: la transformación histórica debe ser estable.
    miembros = dict(bind.execute(sa.text("SELECT id::text,viaje_id::text FROM nucleo.miembro_viaje")).all())
    partes = defaultdict(dict)
    for p in bind.execute(sa.text("SELECT gasto_id::text AS gasto_id,miembro_id::text AS miembro_id,monto_asignado FROM finanzas.parte_gasto")).mappings():
        if p.miembro_id in partes[p.gasto_id] or p.monto_asignado < 0:
            _fallo("partes repetidas o negativas")
        partes[p.gasto_id][p.miembro_id] = p.monto_asignado
    for g in bind.execute(sa.text("SELECT id::text AS id,viaje_id::text AS viaje_id,criterio_tipo,criterio_params,monto_total FROM finanzas.gasto")).mappings():
        actuales, valores = partes[g.id], g.criterio_params
        if any(miembros.get(m) != g.viaje_id for m in actuales):
            _fallo("parte sin integrante del mismo viaje")
        if not isinstance(valores, dict) or any(miembros.get(m) != g.viaje_id for m in valores):
            _fallo("parámetros sin integrantes del mismo viaje")
        if g.criterio_tipo == "IGUALITARIA":
            if valores:
                _fallo("parámetros inesperados en división igualitaria")
            continue  # Los participantes históricos de monto cero no son recuperables.
        try:
            numeros = {m: Decimal(str(v)) for m, v in valores.items()}
        except (InvalidOperation, ValueError):
            _fallo("parámetros no numéricos")
        if not numeros or any(not v.is_finite() or v < 0 for v in numeros.values()):
            _fallo("parámetros vacíos, negativos o no finitos")
        if not set(actuales) <= set(numeros):
            _fallo("partes sin parámetros originales")
        if g.criterio_tipo == "POR_MONTO":
            if any(v != int(v) for v in numeros.values()) or sum(numeros.values()) != g.monto_total:
                _fallo("montos originales inconsistentes")
            esperadas = {m: int(v) for m, v in numeros.items()}
        elif g.criterio_tipo in ("POR_PORCENTAJE", "POR_PARTES"):
            pesos = [(m, float(v)) for m,v in sorted(numeros.items())]
            if any(not math.isfinite(v) for _,v in pesos):
                _fallo("parámetros fuera del rango del algoritmo histórico")
            suma = sum(v for _,v in pesos)
            if g.criterio_tipo == "POR_PORCENTAJE" and abs(suma-100) > 1e-9:
                _fallo("porcentajes originales no suman 100")
            if g.criterio_tipo == "POR_PARTES" and any(v <= 0 or v != int(v) for v in numeros.values()):
                _fallo("pesos originales no enteros positivos")
            if not math.isfinite(suma) or suma <= 0:
                _fallo("suma de parámetros inválida")
            # Mismo redondeo histórico: se contrasta, nunca se reemplaza el importe.
            calculadas = [(m, g.monto_total*v/suma) for m,v in pesos]
            if any(not math.isfinite(v) for _,v in calculadas):
                _fallo("reparto histórico fuera del rango de cálculo")
            bases = [[m,int(v),v-int(v)] for m,v in calculadas]
            resto = g.monto_total-sum(b[1] for b in bases)
            for b in sorted(bases,key=lambda b:(-b[2],b[0])):
                if resto <= 0:
                    break
                b[1] += 1
                resto -= 1
            esperadas = {m:v for m,v,_ in bases}
        else:
            _fallo("criterio no soportado")
        if any(actuales.get(m,0) != v for m,v in esperadas.items()):
            _fallo("parámetros y partes históricas no coinciden")


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("LOCK TABLE finanzas.gasto, finanzas.parte_gasto IN ACCESS EXCLUSIVE MODE")
    _validar_anteriores(bind)
    op.execute("""INSERT INTO finanzas.parte_gasto (id,gasto_id,miembro_id,monto_asignado)
        SELECT gen_random_uuid(),g.id,p.miembro_id::uuid,0 FROM finanzas.gasto g
        CROSS JOIN LATERAL jsonb_object_keys(g.criterio_params) p(miembro_id)
        WHERE NOT EXISTS (SELECT 1 FROM finanzas.parte_gasto t
            WHERE t.gasto_id=g.id AND t.miembro_id=p.miembro_id::uuid)""")
    # Vaciar eventos de los triggers diferidos antes de ALTER TABLE.
    op.execute("SET CONSTRAINTS ALL IMMEDIATE")
    op.create_unique_constraint("parte_gasto_gasto_miembro_uq", "parte_gasto", ["gasto_id","miembro_id"], schema="finanzas")
    op.drop_index("ix_finanzas_parte_gasto_gasto_id", table_name="parte_gasto", schema="finanzas")
    op.create_index("parte_gasto_miembro_idx", "parte_gasto", ["miembro_id"], schema="finanzas")
    op.create_foreign_key("parte_gasto_miembro_id_fkey", "parte_gasto", "miembro_viaje", ["miembro_id"],["id"],
                          source_schema="finanzas", referent_schema="nucleo")
    op.create_check_constraint("parte_gasto_monto_ck", "parte_gasto", "monto_asignado >= 0", schema="finanzas")
    op.create_table("parametro_reparto",
                    sa.Column("gasto_id", UUID(as_uuid=False), primary_key=True),
                    sa.Column("miembro_id", UUID(as_uuid=False), primary_key=True),
                    sa.Column("valor", sa.Numeric(), nullable=False),
                    sa.ForeignKeyConstraint(["gasto_id","miembro_id"], ["finanzas.parte_gasto.gasto_id","finanzas.parte_gasto.miembro_id"],
                                            name="parametro_reparto_parte_fk", ondelete="CASCADE"),
                    sa.CheckConstraint("valor >= 0 AND valor < 'Infinity'::numeric", name="parametro_reparto_valor_ck"), schema="finanzas")
    op.execute("""INSERT INTO finanzas.parametro_reparto (gasto_id,miembro_id,valor)
        SELECT g.id,p.key::uuid,p.value::numeric FROM finanzas.gasto g
        CROSS JOIN LATERAL jsonb_each_text(g.criterio_params) p
        WHERE g.criterio_tipo IN ('POR_PORCENTAJE','POR_PARTES')""")
    op.drop_column("gasto", "criterio_params", schema="finanzas")
    op.execute("SET CONSTRAINTS ALL DEFERRED")


def downgrade() -> None:
    op.add_column("gasto", sa.Column("criterio_params", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")), schema="finanzas")
    op.execute("""UPDATE finanzas.gasto g SET criterio_params=p.valores FROM
        (SELECT gasto_id,jsonb_object_agg(miembro_id::text,valor) valores FROM finanzas.parametro_reparto GROUP BY gasto_id) p
        WHERE g.id=p.gasto_id AND g.criterio_tipo IN ('POR_PORCENTAJE','POR_PARTES')""")
    op.execute("""UPDATE finanzas.gasto g SET criterio_params=p.valores FROM
        (SELECT gasto_id,jsonb_object_agg(miembro_id::text,monto_asignado) valores FROM finanzas.parte_gasto GROUP BY gasto_id) p
        WHERE g.id=p.gasto_id AND g.criterio_tipo='POR_MONTO'""")
    op.execute("SET CONSTRAINTS ALL IMMEDIATE")
    op.drop_table("parametro_reparto", schema="finanzas")
    op.drop_constraint("parte_gasto_monto_ck", "parte_gasto", schema="finanzas", type_="check")
    op.drop_constraint("parte_gasto_miembro_id_fkey", "parte_gasto", schema="finanzas", type_="foreignkey")
    op.drop_index("parte_gasto_miembro_idx", table_name="parte_gasto", schema="finanzas")
    op.drop_constraint("parte_gasto_gasto_miembro_uq", "parte_gasto", schema="finanzas", type_="unique")
    op.create_index("ix_finanzas_parte_gasto_gasto_id", "parte_gasto", ["gasto_id"], schema="finanzas")
    op.execute("SET CONSTRAINTS ALL DEFERRED")
