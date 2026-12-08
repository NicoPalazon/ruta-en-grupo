"""ADR 0015: configuración del viaje y parámetros ligados a partes reales."""
import os
import subprocess
import sys
from uuid import uuid4

import psycopg2
import pytest
from psycopg2 import errors

from .conftest import RAIZ, TEST_DB, viaje_con_grupo


def gasto(org, vid, pagador, participantes, tipo, params, monto=10001):
    return org.post(f'/viajes/{vid}/gastos', {'concepto': 'Reparto relacional',
        'fecha': '2027-01-11', 'moneda': 'ARS', 'categoria': 'COMIDA', 'montoTotal': monto,
        'aportes': [{'miembroId': pagador, 'monto': monto}], 'participantes': participantes,
        'criterio': {'tipo': tipo, 'params': params}})


@pytest.mark.parametrize('tipo,valores,filas', [
    ('IGUALITARIA', None, 0), ('POR_MONTO', [10001, 0], 0),
    ('POR_PORCENTAJE', [100, 0], 2),
])
def test_reparto_reconstruye_criterio_con_participantes_cero_y_sin_duplicar_montos(tipo, valores, filas):
    vid, org, (b,), _, mid = viaje_con_grupo(['Reparto Org', 'Reparto B'])
    a_id, b_id = mid(org), mid(b)
    params = dict(zip([a_id,b_id], valores, strict=True)) if valores else {}
    r = gasto(org, vid, a_id, [a_id,b_id], tipo, params)
    assert r.status_code == 201, r.text
    assert len(r.body['partes']) == 2
    assert sum(p['monto'] for p in r.body['partes']) == 10001
    leido = b.get(f"/viajes/{vid}/gastos/{r.body['id']}").body
    assert leido['criterio'] == r.body['criterio'] == {'tipo': tipo, 'params': params}
    assert b.get(f'/viajes/{vid}/gastos/historial').body['total'] == 1
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute('SELECT count(*) FROM finanzas.porcentaje_de_division WHERE division_id=(SELECT id FROM finanzas.division_gasto WHERE gasto_id=%s)', (r.body['id'],))
        assert cur.fetchone()[0] == filas
        cur.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema='finanzas' AND table_name='gasto' AND column_name='criterio_params'")
        assert cur.fetchone()[0] == 0


def test_parametro_requiere_parte_del_mismo_gasto_y_parte_requiere_miembro_existente():
    vid, org, (b,), _, mid = viaje_con_grupo(['FK Org', 'FK B'])
    a_id,b_id = mid(org),mid(b)
    r = gasto(org,vid,a_id,[a_id], 'IGUALITARIA', {})
    assert r.status_code == 201
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        for query, params, error in [
            ('INSERT INTO finanzas.porcentaje_de_division VALUES ((SELECT id FROM finanzas.division_gasto WHERE gasto_id=%s),%s,50)', (r.body['id'],b_id), errors.ForeignKeyViolation),
            ('UPDATE finanzas.parte_gasto SET miembro_id=%s WHERE division_id=(SELECT id FROM finanzas.division_gasto WHERE gasto_id=%s)', (str(uuid4()),r.body['id']), errors.ForeignKeyViolation),
        ]:
            cur.execute('SAVEPOINT invalido')
            with pytest.raises(error):
                cur.execute(query,params)
            cur.execute('ROLLBACK TO SAVEPOINT invalido')


def test_editar_reparto_limpia_parametros_y_rechaza_claves_ajenas_a_participantes():
    vid, org, (b,), _, mid = viaje_con_grupo(['Editar reparto Org', 'Editar reparto B'])
    a_id,b_id = mid(org),mid(b)
    assert gasto(org,vid,a_id,[a_id], 'POR_PORCENTAJE', {a_id:100,b_id:0}).body['code'] == 'FINANZAS_CRITERIO_INVALIDO'
    assert gasto(org,vid,a_id,[a_id], 'IGUALITARIA', {a_id:100}).body['code'] == 'FINANZAS_CRITERIO_INVALIDO'
    creado = gasto(org,vid,a_id,[a_id,b_id], 'POR_PORCENTAJE', {a_id:60,b_id:40}).body
    nuevo = org.put(f"/viajes/{vid}/gastos/{creado['id']}", {'concepto':'Cambio a igualitaria',
        'fecha':'2027-01-11','moneda':'ARS','montoTotal':10001,'aportes':[{'miembroId':a_id,'monto':10001}],
        'participantes':[a_id,b_id], 'criterio': {'tipo':'IGUALITARIA','params':{}}})
    assert nuevo.status_code == 200, nuevo.text
    assert nuevo.body['criterio'] == {'tipo':'IGUALITARIA','params':{}}
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute('SELECT count(*) FROM finanzas.porcentaje_de_division WHERE division_id=(SELECT id FROM finanzas.division_gasto WHERE gasto_id=%s)', (creado['id'],))
        assert cur.fetchone()[0] == 0


def test_configuracion_persistida_en_viaje_solo_organizador_y_archivo_solo_lectura():
    vid, org, (b,), _, _ = viaje_con_grupo(['Config Org', 'Config B'])
    ruta=f'/viajes/{vid}'
    assert b.put(ruta+'/saldos/simplificacion',{'habilitada':True}).status_code == 403
    assert org.put(ruta+'/saldos/simplificacion',{'habilitada':True}).status_code == 200
    assert b.get(ruta+'/saldos').body['simplificacionHabilitada'] is True
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute('SELECT simplificacion_deudas FROM nucleo.viaje WHERE id=%s',(vid,))
        assert cur.fetchone()[0] is True
        cur.execute("SELECT to_regclass('finanzas.simplificacion_deudas'),to_regclass('finanzas.presupuesto_viaje')")
        assert cur.fetchone() == (None,None)
    assert org.post(ruta+'/finalizar').status_code == 200
    assert org.put(ruta+'/saldos/simplificacion',{'habilitada':False}).status_code == 409


def test_retirar_por_partes_conserva_dinero_y_participantes_incluso_eliminados():
    vid, org, (b,), _, mid = viaje_con_grupo(['Retirar Org', 'Retirar B'])
    a_id,b_id = mid(org),mid(b)
    assert gasto(org,vid,a_id,[a_id,b_id],'POR_PARTES',{a_id:2,b_id:1},300).status_code == 422
    creados = [gasto(org,vid,a_id,[a_id,b_id],'POR_MONTO',{a_id:200,b_id:100},300).body for _ in range(2)]
    assert org.delete(f"/viajes/{vid}/gastos/{creados[1]['id']}").status_code == 204
    porcentaje = gasto(org,vid,a_id,[a_id,b_id],'POR_PORCENTAJE',{a_id:60,b_id:40}).body
    antes = org.get(f'/viajes/{vid}/saldos').body
    ids = [g['id'] for g in creados]

    def migrar(accion,destino):
        subprocess.run([sys.executable,'-m','alembic',accion,destino],cwd=RAIZ,
            env={**os.environ,'DATABASE_URL':TEST_DB},check=True,capture_output=True,text=True)

    def dinero():
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('SELECT id,gasto_id,miembro_id,monto_asignado FROM finanzas.parte_gasto WHERE gasto_id=ANY(%s::uuid[]) ORDER BY id',(ids,))
            partes = cur.fetchall()
            cur.execute('SELECT gasto_id,miembro_id,monto_pagado FROM finanzas.aporte_gasto WHERE gasto_id=ANY(%s::uuid[]) ORDER BY gasto_id,miembro_id',(ids,))
            return partes,cur.fetchall()

    try:
        migrar('downgrade','0014')
        original = dinero()
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute("UPDATE finanzas.gasto SET criterio_tipo='POR_PARTES' WHERE id=ANY(%s::uuid[])",(ids,))
            for gid in ids:
                cur.execute('INSERT INTO finanzas.parametro_reparto VALUES (%s,%s,2),(%s,%s,1)',(gid,a_id,gid,b_id))
        migrar('upgrade','0015')
        assert dinero() == original
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('SELECT criterio_tipo FROM finanzas.gasto WHERE id=ANY(%s::uuid[])',(ids,))
            assert cur.fetchall() == [('POR_MONTO',),('POR_MONTO',)]
            cur.execute('SELECT count(*) FROM finanzas.parametro_reparto WHERE gasto_id=ANY(%s::uuid[])',(ids,))
            assert cur.fetchone()[0] == 0
            cur.execute('SELECT count(*) FROM finanzas.parametro_reparto WHERE gasto_id=%s',(porcentaje['id'],))
            assert cur.fetchone()[0] == 2
            cur.execute("SELECT count(*) FROM finanzas.criterio_division WHERE codigo='POR_PARTES'")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema='finanzas' AND table_name='criterio_division' AND column_name='visible_formulario'")
            assert cur.fetchone()[0] == 0
            cur.execute('SAVEPOINT criterio_invalido')
            with pytest.raises(errors.ForeignKeyViolation):
                cur.execute("UPDATE finanzas.gasto SET criterio_tipo='POR_PARTES' WHERE id=%s",(ids[0],))
            cur.execute('ROLLBACK TO SAVEPOINT criterio_invalido')
        migrar('downgrade','0014')
        # Volver a la estructura anterior no inventa los pesos eliminados.
        assert dinero() == original
    finally:
        migrar('upgrade','head')
    org.reingresar()

    assert org.get(f'/viajes/{vid}/saldos').body == antes


def test_migraciones_conservan_preferencia_y_repartos_y_rechazan_parametros_huerfanos():
    vid, org, (b,), _, mid = viaje_con_grupo(['Migrar reparto Org', 'Migrar reparto B'])
    a_id,b_id=mid(org),mid(b)
    r = gasto(org,vid,a_id,[a_id,b_id],'POR_PORCENTAJE',{a_id:100,b_id:0}).body
    ruta=f'/viajes/{vid}'
    antes = org.get(ruta+'/saldos').body

    def migrar(accion,destino,check=True):
        return subprocess.run([sys.executable,'-m','alembic',accion,destino],cwd=RAIZ,
            env={**os.environ,'DATABASE_URL':TEST_DB},check=check,capture_output=True,text=True)

    try:
        migrar('downgrade','0011')
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('UPDATE finanzas.simplificacion_deudas SET habilitada=true WHERE viaje_id=%s',(vid,))
            cur.execute("INSERT INTO finanzas.presupuesto_viaje VALUES (%s,12345,'ARS')",(vid,))
            # Simular la omisión de partes cero de la implementación histórica.
            cur.execute('DELETE FROM finanzas.parte_gasto WHERE gasto_id=%s AND monto_asignado=0',(r['id'],))
        migrar('upgrade','0013')
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('UPDATE finanzas.gasto SET criterio_params=criterio_params || jsonb_build_object(%s::text,0) WHERE id=%s',(str(uuid4()),r['id']))
        falla=migrar('upgrade','0014',False)
        assert falla.returncode != 0 and '0014:' in falla.stderr
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('UPDATE finanzas.gasto SET criterio_params=jsonb_build_object(%s::text,100,%s::text,0) WHERE id=%s',(a_id,b_id,r['id']))
        migrar('upgrade','head')
    finally:
        # Si falla antes de restaurar, conservar el contexto del error en pytest.
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute("SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='finanzas' AND table_name='gasto' AND column_name='criterio_params')")
            if cur.fetchone()[0]:
                cur.execute('UPDATE finanzas.gasto SET criterio_params=jsonb_build_object(%s::text,100,%s::text,0) WHERE id=%s',(a_id,b_id,r['id']))
        migrar('upgrade','head')
    org.reingresar()
    leido=org.get(ruta+f"/gastos/{r['id']}").body
    assert leido['id']==r['id'] and leido['criterio']==r['criterio']
    assert {p['miembroId']:p['monto'] for p in leido['partes']} == {a_id:10001,b_id:0}
    saldo=org.get(ruta+'/saldos').body
    assert saldo['saldos']==antes['saldos'] and saldo['totalGastado']==antes['totalGastado']
    assert saldo['simplificacionHabilitada'] is True


def test_0017_division_obligatoria_tipo_y_cobertura_al_commit():
    vid, org, (b,), _, mid = viaje_con_grupo(['División Org', 'División B'])
    ana, beto = mid(org), mid(b)
    creado = gasto(org, vid, ana, [ana,beto], 'POR_PORCENTAJE', {ana:60,beto:40}, 10001).body
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute('SELECT id FROM finanzas.division_gasto WHERE gasto_id=%s', (creado['id'],))
        did = cur.fetchone()[0]
        for sentencia in [
            "UPDATE finanzas.division_gasto SET tipo='INVALIDO' WHERE id=%s",
            "UPDATE finanzas.division_gasto SET tipo='IGUALITARIA' WHERE id=%s",
            "DELETE FROM finanzas.division_gasto WHERE id=%s",
            "DELETE FROM finanzas.porcentaje_de_division WHERE division_id=%s",
            "UPDATE finanzas.porcentaje_de_division SET porcentaje=1 WHERE division_id=%s",
        ]:
            cur.execute('SAVEPOINT cambio')
            with pytest.raises(errors.CheckViolation):
                cur.execute(sentencia,(did,))
                cur.execute('SET CONSTRAINTS ALL IMMEDIATE')
            cur.execute('ROLLBACK TO SAVEPOINT cambio')
    leido = org.get(f"/viajes/{vid}/gastos/{creado['id']}").body
    assert leido['criterio'] == creado['criterio']
    assert {p['miembroId']: p['monto'] for p in leido['partes']} == {ana:6001, beto:4000}
