"""API-11. División por gasto y porcentajes por participante, sin catálogo."""
from importlib import import_module

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

# La conexión de Alembic usa psycopg2. Todo el DDL y el traspaso son transaccionales.
def sql(script):
    op.get_bind().exec_driver_sql(script, execution_options={"no_parameters": True})


def upgrade():
    sql("""
    LOCK TABLE finanzas.gasto, finanzas.aporte_gasto, finanzas.parte_gasto,
               finanzas.parametro_reparto, finanzas.criterio_division IN ACCESS EXCLUSIVE MODE;
    """)
    import_module("migrations.versions.0002_finanzas_invariantes").downgrade()
    sql("""
    CREATE TABLE finanzas.division_gasto (
        id uuid PRIMARY KEY,
        gasto_id uuid NOT NULL UNIQUE REFERENCES finanzas.gasto ON DELETE CASCADE,
        tipo text NOT NULL CONSTRAINT division_tipo_ck CHECK (tipo IN ('IGUALITARIA','POR_MONTO','POR_PORCENTAJE'))
    );
    -- En la conversión, reutilizar el UUID permite renombrar los vínculos sin recalcular las partes.
    INSERT INTO finanzas.division_gasto SELECT id,id,criterio_tipo FROM finanzas.gasto;
    ALTER TABLE finanzas.gasto DROP COLUMN criterio_tipo;
    DROP TABLE finanzas.criterio_division;
    ALTER TABLE finanzas.parte_gasto DROP CONSTRAINT parte_gasto_gasto_id_fkey;
    ALTER TABLE finanzas.parte_gasto RENAME COLUMN gasto_id TO division_id;
    ALTER TABLE finanzas.parte_gasto ADD FOREIGN KEY (division_id) REFERENCES finanzas.division_gasto ON DELETE CASCADE;
    ALTER TABLE finanzas.parte_gasto RENAME CONSTRAINT parte_gasto_gasto_miembro_uq TO parte_gasto_division_miembro_uq;
    ALTER TABLE finanzas.parametro_reparto RENAME TO porcentaje_de_division;
    ALTER TABLE finanzas.porcentaje_de_division RENAME COLUMN gasto_id TO division_id;
    ALTER TABLE finanzas.porcentaje_de_division RENAME COLUMN valor TO porcentaje;
    ALTER TABLE finanzas.porcentaje_de_division DROP CONSTRAINT parametro_reparto_valor_ck,
        ADD CONSTRAINT porcentaje_de_division_valor_ck CHECK (porcentaje BETWEEN 0 AND 100);
    ALTER TABLE finanzas.porcentaje_de_division RENAME CONSTRAINT parametro_reparto_parte_fk TO porcentaje_de_division_parte_fk;
    ALTER TABLE finanzas.porcentaje_de_division RENAME CONSTRAINT parametro_reparto_pkey TO porcentaje_de_division_pkey;
    ALTER TABLE finanzas.aporte_gasto DROP COLUMN id,
        ADD PRIMARY KEY (gasto_id,miembro_id),
        ADD FOREIGN KEY (miembro_id) REFERENCES nucleo.miembro_viaje,
        ADD CONSTRAINT aporte_monto_ck CHECK (monto_pagado > 0);
    DROP INDEX finanzas.ix_finanzas_aporte_gasto_gasto_id;
    """)
    sql("""
    CREATE FUNCTION finanzas.comprobar_gasto(gid uuid) RETURNS void LANGUAGE plpgsql AS $$
    DECLARE total bigint; division uuid; criterio text; pagado numeric; asignado numeric;
            partes bigint; porcentajes bigint; suma numeric;
    BEGIN
        SELECT monto_total INTO total FROM finanzas.gasto WHERE id=gid FOR NO KEY UPDATE;
        IF NOT FOUND THEN RETURN; END IF;
        SELECT id,tipo INTO division,criterio FROM finanzas.division_gasto WHERE gasto_id=gid;
        SELECT sum(monto_pagado) INTO pagado FROM finanzas.aporte_gasto WHERE gasto_id=gid;
        SELECT sum(p.monto_asignado), count(*), count(r.porcentaje), sum(r.porcentaje)
          INTO asignado, partes, porcentajes, suma
          FROM finanzas.parte_gasto p LEFT JOIN finanzas.porcentaje_de_division r USING (division_id,miembro_id)
         WHERE p.division_id=division;
        IF division IS NULL OR pagado IS DISTINCT FROM total OR asignado IS DISTINCT FROM total
           OR (criterio='POR_PORCENTAJE' AND (partes<>porcentajes OR suma IS DISTINCT FROM 100))
           OR (criterio<>'POR_PORCENTAJE' AND porcentajes<>0) THEN
            RAISE EXCEPTION 'FINANZAS_DISTRIBUCION_INVALIDA: gasto %',gid USING ERRCODE='check_violation';
        END IF;
    END $$;
    SELECT finanzas.comprobar_gasto(id) FROM finanzas.gasto;
    CREATE FUNCTION finanzas.validar_distribucion_gasto() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE anterior uuid; actual uuid; gid uuid;
    BEGIN
        IF TG_OP <> 'INSERT' THEN anterior := (to_jsonb(OLD)->>TG_ARGV[0])::uuid; END IF;
        IF TG_OP <> 'DELETE' THEN actual := (to_jsonb(NEW)->>TG_ARGV[0])::uuid; END IF;
        FOR gid IN
            SELECT DISTINCT CASE WHEN TG_ARGV[0]='division_id' THEN d.gasto_id ELSE k.id END
            FROM unnest(ARRAY[anterior,actual]) k(id)
            LEFT JOIN finanzas.division_gasto d ON d.id=k.id
            WHERE k.id IS NOT NULL ORDER BY 1
        LOOP
            PERFORM finanzas.comprobar_gasto(gid);
        END LOOP;
        RETURN NULL;
    END $$;
    """)
    for tabla, clave in (("gasto","id"), ("aporte_gasto","gasto_id"), ("division_gasto","gasto_id"),
                         ("parte_gasto","division_id"), ("porcentaje_de_division","division_id")):
        sql(f"""CREATE CONSTRAINT TRIGGER {tabla}_distribucion_chk AFTER INSERT OR UPDATE OR DELETE ON finanzas.{tabla}
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION finanzas.validar_distribucion_gasto('{clave}')""")


def downgrade():
    sql("""LOCK TABLE finanzas.gasto, finanzas.division_gasto, finanzas.aporte_gasto, finanzas.parte_gasto,
                      finanzas.porcentaje_de_division IN ACCESS EXCLUSIVE MODE""")
    for tabla in ("gasto","aporte_gasto","division_gasto","parte_gasto","porcentaje_de_division"):
        sql(f"DROP TRIGGER {tabla}_distribucion_chk ON finanzas.{tabla}")
    sql("""
    DROP FUNCTION finanzas.validar_distribucion_gasto();
    DROP FUNCTION finanzas.comprobar_gasto(uuid);
    CREATE TABLE finanzas.criterio_division (codigo text PRIMARY KEY, nombre text NOT NULL);
    INSERT INTO finanzas.criterio_division VALUES
        ('IGUALITARIA','En partes iguales'),('POR_MONTO','Por monto exacto'),('POR_PORCENTAJE','Por porcentaje');
    ALTER TABLE finanzas.gasto ADD COLUMN criterio_tipo text;
    UPDATE finanzas.gasto g SET criterio_tipo=d.tipo FROM finanzas.division_gasto d WHERE d.gasto_id=g.id;
    ALTER TABLE finanzas.gasto ALTER COLUMN criterio_tipo SET NOT NULL,
        ADD CONSTRAINT gasto_criterio_tipo_fkey FOREIGN KEY (criterio_tipo) REFERENCES finanzas.criterio_division;
    ALTER TABLE finanzas.porcentaje_de_division DROP CONSTRAINT porcentaje_de_division_parte_fk;
    ALTER TABLE finanzas.parte_gasto DROP CONSTRAINT parte_gasto_division_id_fkey;
    ALTER TABLE finanzas.porcentaje_de_division RENAME TO parametro_reparto;
    ALTER TABLE finanzas.parametro_reparto RENAME COLUMN porcentaje TO valor;
    ALTER TABLE finanzas.parametro_reparto RENAME COLUMN division_id TO gasto_id;
    ALTER TABLE finanzas.parte_gasto RENAME COLUMN division_id TO gasto_id;
    UPDATE finanzas.parametro_reparto p SET gasto_id=d.gasto_id FROM finanzas.division_gasto d WHERE d.id=p.gasto_id AND d.id<>d.gasto_id;
    UPDATE finanzas.parte_gasto p SET gasto_id=d.gasto_id FROM finanzas.division_gasto d WHERE d.id=p.gasto_id AND d.id<>d.gasto_id;
    ALTER TABLE finanzas.parte_gasto ADD FOREIGN KEY (gasto_id) REFERENCES finanzas.gasto ON DELETE CASCADE;
    ALTER TABLE finanzas.parte_gasto RENAME CONSTRAINT parte_gasto_division_miembro_uq TO parte_gasto_gasto_miembro_uq;
    ALTER TABLE finanzas.parametro_reparto ADD CONSTRAINT parametro_reparto_parte_fk FOREIGN KEY (gasto_id,miembro_id)
        REFERENCES finanzas.parte_gasto(gasto_id,miembro_id) ON DELETE CASCADE;
    ALTER TABLE finanzas.parametro_reparto DROP CONSTRAINT porcentaje_de_division_valor_ck,
        ADD CONSTRAINT parametro_reparto_valor_ck CHECK(valor>=0 AND valor<'Infinity'::numeric);
    ALTER TABLE finanzas.parametro_reparto RENAME CONSTRAINT porcentaje_de_division_pkey TO parametro_reparto_pkey;
    ALTER TABLE finanzas.aporte_gasto DROP CONSTRAINT aporte_gasto_pkey,
        DROP CONSTRAINT aporte_gasto_miembro_id_fkey, DROP CONSTRAINT aporte_monto_ck,
        ADD COLUMN id uuid DEFAULT gen_random_uuid() PRIMARY KEY;
    ALTER TABLE finanzas.aporte_gasto ALTER COLUMN id DROP DEFAULT;
    CREATE INDEX ix_finanzas_aporte_gasto_gasto_id ON finanzas.aporte_gasto(gasto_id);
    DROP TABLE finanzas.division_gasto;
    """)
    import_module("migrations.versions.0002_finanzas_invariantes").upgrade()
