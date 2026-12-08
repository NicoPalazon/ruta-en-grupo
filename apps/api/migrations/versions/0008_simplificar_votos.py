"""Voto por opción, efectos explícitos y responsabilidades de Decisiones (ADR 0013)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

COMPROBACIONES = {
    "voto asociado a una encuesta distinta de su opción": """SELECT 1 FROM decisiones.voto v
        JOIN decisiones.opcion_encuesta o ON o.id=v.opcion_id WHERE v.encuesta_id<>o.encuesta_id""",
    "voto ponderado distinto de uno": "SELECT 1 FROM decisiones.voto WHERE valor_preferencia<>1",
    "criterio de votación no soportado": "SELECT 1 FROM decisiones.encuesta WHERE criterio_votacion<>'MAYORIA_SIMPLE'",
    "posición no positiva o repetida": """SELECT 1 FROM decisiones.opcion_encuesta GROUP BY encuesta_id, orden
        HAVING orden<=0 OR count(*)>1""",
    "estado o resultado de encuesta incoherente": """SELECT 1 FROM decisiones.encuesta
        WHERE estado NOT IN ('ABIERTA','EMPATADA','CERRADA') OR modo_respuesta NOT IN ('UNICA','MULTIPLE')
        OR (estado='CERRADA')<>(opcion_ganadora_id IS NOT NULL)
        OR (resultado_aplicado AND estado<>'CERRADA')""",
}

CHECKS = {
    "encuesta": {
        "encuesta_estado_ck": "estado IN ('ABIERTA', 'EMPATADA', 'CERRADA')",
        "encuesta_modo_ck": "modo_respuesta IN ('UNICA', 'MULTIPLE')",
        "encuesta_ganadora_ck": "(estado = 'CERRADA') = (opcion_ganadora_id IS NOT NULL)",
        "encuesta_aplicacion_ck": "NOT resultado_aplicado OR estado = 'CERRADA'",
    },
    "opcion_encuesta": {
        "opcion_posicion_ck": "posicion > 0",
        "opcion_efecto_ck": "efecto IN ('APROBAR', 'RECHAZAR')",
    },
}


def upgrade() -> None:
    # Se detiene antes de transformar datos ambiguos; no corrige votos por adivinación.
    conexion = op.get_bind()
    op.execute("LOCK TABLE decisiones.encuesta, decisiones.opcion_encuesta, decisiones.voto IN ACCESS EXCLUSIVE MODE")
    for motivo, consulta in COMPROBACIONES.items():
        if conexion.execute(sa.text(f"SELECT EXISTS ({consulta})")).scalar():
            raise RuntimeError(f"0008: {motivo}; revisar los datos antes de migrar")

    op.drop_constraint("voto_encuesta_miembro_opcion_uq", "voto", schema="decisiones", type_="unique")
    op.drop_constraint("voto_encuesta_id_fkey", "voto", schema="decisiones", type_="foreignkey")
    op.drop_column("voto", "encuesta_id", schema="decisiones")
    op.drop_column("voto", "valor_preferencia", schema="decisiones")
    op.drop_column("encuesta", "criterio_votacion", schema="decisiones")
    op.alter_column("opcion_encuesta", "orden", new_column_name="posicion", schema="decisiones")
    op.add_column("opcion_encuesta", sa.Column("efecto", sa.Text()), schema="decisiones")
    op.execute("UPDATE decisiones.opcion_encuesta SET efecto=CASE WHEN es_rechazo THEN 'RECHAZAR' ELSE 'APROBAR' END")
    op.alter_column("opcion_encuesta", "efecto", nullable=False, server_default="APROBAR", schema="decisiones")
    op.drop_column("opcion_encuesta", "es_rechazo", schema="decisiones")
    op.create_unique_constraint("voto_opcion_miembro_uq", "voto", ["opcion_id", "miembro_id"], schema="decisiones")
    op.create_unique_constraint("opcion_encuesta_posicion_uq", "opcion_encuesta", ["encuesta_id", "posicion"], schema="decisiones")
    # La UNIQUE anterior ya cubre el prefijo encuesta_id y el orden por posición.
    op.drop_index("ix_decisiones_opcion_encuesta_encuesta_id", table_name="opcion_encuesta", schema="decisiones")
    for tabla, checks in CHECKS.items():
        for nombre, expresion in checks.items():
            op.create_check_constraint(nombre, tabla, expresion, schema="decisiones")


def downgrade() -> None:
    for tabla, checks in CHECKS.items():
        for nombre in checks:
            op.drop_constraint(nombre, tabla, schema="decisiones", type_="check")
    op.create_index("ix_decisiones_opcion_encuesta_encuesta_id", "opcion_encuesta", ["encuesta_id"], schema="decisiones")
    op.drop_constraint("opcion_encuesta_posicion_uq", "opcion_encuesta", schema="decisiones", type_="unique")
    op.drop_constraint("voto_opcion_miembro_uq", "voto", schema="decisiones", type_="unique")
    op.add_column("opcion_encuesta", sa.Column("es_rechazo", sa.Boolean(), nullable=False, server_default="false"), schema="decisiones")
    op.execute("UPDATE decisiones.opcion_encuesta SET es_rechazo=(efecto='RECHAZAR')")
    op.drop_column("opcion_encuesta", "efecto", schema="decisiones")
    op.alter_column("opcion_encuesta", "posicion", new_column_name="orden", schema="decisiones")
    op.add_column("encuesta", sa.Column("criterio_votacion", sa.Text(), nullable=False, server_default="MAYORIA_SIMPLE"), schema="decisiones")
    op.alter_column("encuesta", "criterio_votacion", server_default=None, schema="decisiones")
    op.add_column("voto", sa.Column("valor_preferencia", sa.Integer(), nullable=False, server_default="1"), schema="decisiones")
    op.add_column("voto", sa.Column("encuesta_id", postgresql.UUID(as_uuid=False)), schema="decisiones")
    op.execute("UPDATE decisiones.voto v SET encuesta_id=o.encuesta_id FROM decisiones.opcion_encuesta o WHERE o.id=v.opcion_id")
    op.alter_column("voto", "encuesta_id", nullable=False, schema="decisiones")
    op.create_foreign_key("voto_encuesta_id_fkey", "voto", "encuesta", ["encuesta_id"], ["id"],
                          source_schema="decisiones", referent_schema="decisiones", ondelete="CASCADE")
    op.create_unique_constraint("voto_encuesta_miembro_opcion_uq", "voto", ["encuesta_id", "miembro_id", "opcion_id"], schema="decisiones")
