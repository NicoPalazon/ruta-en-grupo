"""F1/F2/F3 (CONTEXT.md §6): Σ aportes = Σ partes = monto_total, respaldado en la base.

Constraint trigger DIFERIDO: se evalúa al COMMIT, así el agregado puede reescribirse dentro de la
transacción. Es defensa en profundidad: el dominio ya lo valida.

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE OR REPLACE FUNCTION finanzas.validar_distribucion_gasto() RETURNS trigger AS $$
DECLARE
  gid uuid; total bigint; sum_aportes bigint; sum_partes bigint;
BEGIN
  IF TG_TABLE_NAME = 'gasto' THEN gid := NEW.id;
  ELSIF TG_OP = 'DELETE' THEN gid := OLD.gasto_id;
  ELSE gid := NEW.gasto_id;
  END IF;
  SELECT monto_total INTO total FROM finanzas.gasto WHERE id = gid;
  IF NOT FOUND THEN RETURN NULL; END IF;  -- el gasto fue borrado (cascade)
  SELECT COALESCE(SUM(monto_pagado), 0) INTO sum_aportes FROM finanzas.aporte_gasto WHERE gasto_id = gid;
  SELECT COALESCE(SUM(monto_asignado), 0) INTO sum_partes FROM finanzas.parte_gasto WHERE gasto_id = gid;
  IF sum_aportes <> total OR sum_partes <> total THEN
    RAISE EXCEPTION 'FINANZAS_DISTRIBUCION_INVALIDA: gasto % total=% aportes=% partes=%', gid, total, sum_aportes, sum_partes
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NULL;
END;
$$ LANGUAGE plpgsql;
""")
    for tabla, ops in (("gasto", "INSERT OR UPDATE"), ("aporte_gasto", "INSERT OR UPDATE OR DELETE"), ("parte_gasto", "INSERT OR UPDATE OR DELETE")):
        op.execute(f"""
CREATE CONSTRAINT TRIGGER {tabla}_distribucion_chk AFTER {ops} ON finanzas.{tabla}
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION finanzas.validar_distribucion_gasto();
""")


def downgrade() -> None:
    for tabla in ("gasto", "aporte_gasto", "parte_gasto"):
        op.execute(f"DROP TRIGGER IF EXISTS {tabla}_distribucion_chk ON finanzas.{tabla}")
    op.execute("DROP FUNCTION IF EXISTS finanzas.validar_distribucion_gasto()")
