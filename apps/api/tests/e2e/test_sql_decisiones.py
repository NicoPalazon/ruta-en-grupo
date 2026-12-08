"""Persistencia real, migración e integridad del modelo simplificado (ADR 0013)."""
from __future__ import annotations

import os
import subprocess
import sys
from uuid import uuid4

import psycopg2
import pytest
from psycopg2 import errors

from .conftest import RAIZ, TEST_DB, viaje_con_grupo
from .test_votaciones_itinerario_archivo import opcion_con_efecto, propuesta


def abrir(c, vid, ps, modo='UNICA'):
    r = c.post(f'/viajes/{vid}/encuestas', {'pregunta': '¿Qué elegimos?', 'propuestaIds': [p['id'] for p in ps], 'modoRespuesta': modo})
    assert r.status_code == 201, r.text
    return r.body


def test_join_y_reemplazo_aislados_por_encuesta_y_viaje():
    vid, org, (b,), _, _ = viaje_con_grupo(['SQL Org', 'SQL Beto'])
    otra_vid, otra_org, _, _, _ = viaje_con_grupo(['SQL Otro viaje'])
    e1 = abrir(org, vid, [propuesta(org, vid, t) for t in ['A', 'B', 'C']], 'MULTIPLE')
    e2 = abrir(org, vid, [propuesta(org, vid, 'D')])
    e3 = abrir(otra_org, otra_vid, [propuesta(otra_org, otra_vid, 'E')])
    raiz = f'/viajes/{vid}/encuestas'
    ids = [o['id'] for o in e1['opciones']]
    assert all('posicion' not in o for o in e1['opciones'])
    assert all(o['efecto'] == 'APROBAR' and 'orden' not in o and 'esRechazo' not in o for o in e1['opciones'])
    assert b.put(f"{raiz}/{e1['id']}/voto", {'opcionIds': ids[:2]}).status_code == 200
    assert b.put(f"{raiz}/{e2['id']}/voto", {'opcionId': opcion_con_efecto(e2, 'RECHAZAR')}).status_code == 200
    assert otra_org.put(f"/viajes/{otra_vid}/encuestas/{e3['id']}/voto", {'opcionId': opcion_con_efecto(e3, 'APROBAR')}).status_code == 200
    assert org.put(f"{raiz}/{e1['id']}/voto", {'opcionId': ids[0]}).status_code == 200
    listado = {e['id']: e for e in b.get(raiz).body}
    assert set(listado) == {e1['id'], e2['id']}
    assert listado[e1['id']]['totalVotos'] == 2
    assert [o['votos'] for o in listado[e1['id']]['opciones']] == [2, 1, 0]
    assert b.put(f"{raiz}/{e1['id']}/voto", {'opcionId': e2['opciones'][0]['id']}).status_code == 404
    assert b.get(f"{raiz}/{e3['id']}").status_code == 404
    assert b.put(f"{raiz}/{e1['id']}/voto", {'opcionId': ids[2]}).status_code == 200
    assert [o['votos'] for o in org.get(f"{raiz}/{e1['id']}").body['opciones']] == [1, 0, 1]
    assert b.delete(f"{raiz}/{e2['id']}/voto").status_code == 204
    assert org.get(f"{raiz}/{e2['id']}").body['totalVotos'] == 0
    assert org.get(f"{raiz}/{e1['id']}").body['totalVotos'] == 2
    assert otra_org.get(f"/viajes/{otra_vid}/encuestas/{e3['id']}").body['totalVotos'] == 1


def test_constraints_de_opciones_y_votos_y_cascada_transitiva():
    vid, org, _, _, miembro = viaje_con_grupo(['Constraints Org'])
    e = abrir(org, vid, [propuesta(org, vid)])
    opcion = e['opciones'][0]['id']
    assert org.put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {'opcionId': opcion}).status_code == 200
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        casos = [
            (errors.UniqueViolation, "INSERT INTO decisiones.voto (id,opcion_id,miembro_id,fecha_hora) VALUES (%s,%s,%s,now())", (str(uuid4()), opcion, miembro(org))),
            (errors.ForeignKeyViolation, "INSERT INTO decisiones.voto (id,opcion_id,miembro_id,fecha_hora) VALUES (%s,%s,%s,now())", (str(uuid4()), str(uuid4()), miembro(org))),
            (errors.CheckViolation, "UPDATE decisiones.opcion_encuesta SET efecto='OTRO' WHERE id=%s", (opcion,)),
            (errors.CheckViolation, "UPDATE decisiones.encuesta SET estado='OTRO' WHERE id=%s", (e['id'],)),
            (errors.CheckViolation, "UPDATE decisiones.encuesta SET modo_respuesta='OTRO' WHERE id=%s", (e['id'],)),
            (errors.CheckViolation, "UPDATE decisiones.encuesta SET estado='CERRADA' WHERE id=%s", (e['id'],)),
            (errors.CheckViolation, "UPDATE decisiones.encuesta SET resultado_aplicado=true WHERE id=%s", (e['id'],)),
        ]
        for error, sql, params in casos:
            cur.execute('SAVEPOINT invalido')
            with pytest.raises(error):
                cur.execute(sql, params)
            cur.execute('ROLLBACK TO SAVEPOINT invalido')
        # Verificación física en la DB de pruebas, sin introducir una operación HTTP de borrado.
        cur.execute('DELETE FROM decisiones.encuesta WHERE id=%s', (e['id'],))
        cur.execute('SELECT count(*) FROM decisiones.voto WHERE opcion_id=%s', (opcion,))
        assert cur.fetchone()[0] == 0
        conn.rollback()


def test_0009_retira_posicion_sin_cambiar_opciones_votos_ni_resultado():
    vid, org, _, _, _ = viaje_con_grupo(['Sin orden Org'])
    e = abrir(org, vid, [propuesta(org, vid)])
    raiz = f"/viajes/{vid}/encuestas/{e['id']}"
    no_id = opcion_con_efecto(e, 'RECHAZAR')
    assert org.put(raiz+'/voto', {'opcionId': no_id}).status_code == 200
    antes = org.post(raiz+'/cerrar').body
    assert next(o for o in antes['opciones'] if o['id'] == no_id)['votos'] == 1
    assert all('posicion' not in o and 'orden' not in o for o in antes['opciones'])
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute('SELECT id,opcion_id,miembro_id,fecha_hora FROM decisiones.voto WHERE opcion_id=%s', (no_id,))
        votos = cur.fetchall()

    def migrar(accion, destino):
        subprocess.run([sys.executable, '-m', 'alembic', accion, destino], cwd=RAIZ,
                       env={**os.environ, 'DATABASE_URL': TEST_DB}, check=True, capture_output=True, text=True)

    try:
        migrar('downgrade', '0008')
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('UPDATE decisiones.opcion_encuesta SET posicion=posicion+1000 WHERE encuesta_id=%s', (e['id'],))
        migrar('upgrade', '0009')
    finally:
        migrar('upgrade', 'head')
    org.reingresar()
    assert org.get(raiz).body == antes
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema='decisiones' AND table_name='opcion_encuesta' AND column_name IN ('orden','posicion')")
        assert cur.fetchone()[0] == 0
        cur.execute('SELECT id,opcion_id,miembro_id,fecha_hora FROM decisiones.voto WHERE opcion_id=%s', (no_id,))
        assert cur.fetchall() == votos
        cur.execute("SELECT indexdef FROM pg_indexes WHERE schemaname='decisiones' AND indexname='opcion_encuesta_encuesta_idx'")
        assert '(encuesta_id)' in cur.fetchone()[0]


def test_reapertura_no_toma_propuestas_de_otras_votaciones_y_anulacion_no_es_rechazo():
    vid, org, _, _, _ = viaje_con_grupo(['Estados Org'])
    a, b = [propuesta(org, vid, t) for t in ['A', 'B']]
    e = abrir(org, vid, [a, b])
    raiz = f'/viajes/{vid}'
    org.put(f"{raiz}/encuestas/{e['id']}/voto", {'opcionId': next(o['id'] for o in e['opciones'] if o['propuestaId'] == a['id'])})
    d = org.post(f"{raiz}/encuestas/{e['id']}/cerrar").body['decisionId']
    otra = abrir(org, vid, [b])
    r = org.post(f'{raiz}/decisiones/{d}/reabrir')
    assert r.status_code == 409 and r.body['code'] == 'DECISIONES_PROPUESTA_OCUPADA'
    assert len(org.get(raiz+'/itinerario').body['pendientes']) == 1
    assert org.get(f"{raiz}/encuestas/{e['id']}").body['estado'] == 'CERRADA'
    assert org.get(f"{raiz}/encuestas/{otra['id']}").body['estado'] == 'ABIERTA'
    assert org.post(f'{raiz}/decisiones/{d}/anular').status_code == 204
    vista = org.get(f"{raiz}/encuestas/{e['id']}").body
    assert vista['resultadoAplicado'] and vista['decisionId'] is None
    assert next(o for o in vista['opciones'] if o['id'] == vista['opcionGanadoraId'])['efecto'] == 'APROBAR'
    r = org.post(raiz+'/decisiones', {'propuestaId': a['id'], 'encuestaId': e['id']})
    assert r.status_code == 409 and r.body['code'] == 'DECISIONES_DECISION_NO_VIGENTE'


def test_0008_conserva_respuestas_y_resultados_y_rechaza_datos_ambiguos():
    vid, org, (b,), _, _ = viaje_con_grupo(['Migrar SQL Org', 'Migrar SQL Beto'])
    raiz = f'/viajes/{vid}'
    e = abrir(org, vid, [propuesta(org, vid, t) for t in ['A', 'B']], 'MULTIPLE')
    org.put(f"{raiz}/encuestas/{e['id']}/voto", {'opcionIds': [o['id'] for o in e['opciones']]})
    b.put(f"{raiz}/encuestas/{e['id']}/voto", {'opcionId': e['opciones'][0]['id']})
    assert org.post(f"{raiz}/encuestas/{e['id']}/cerrar").status_code == 200
    negativa = abrir(org, vid, [propuesta(org, vid, 'Rechazar')])
    no_id = opcion_con_efecto(negativa, 'RECHAZAR')
    org.put(f"{raiz}/encuestas/{negativa['id']}/voto", {'opcionId': no_id})
    org.post(f"{raiz}/encuestas/{negativa['id']}/cerrar")
    encuestas = org.get(raiz+'/encuestas').body
    decisiones = org.get(raiz+'/decisiones').body
    itinerario = org.get(raiz+'/itinerario').body
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute('SELECT v.id,v.opcion_id,v.miembro_id,v.fecha_hora FROM decisiones.voto v JOIN decisiones.opcion_encuesta o ON o.id=v.opcion_id WHERE o.encuesta_id IN (%s,%s) ORDER BY v.id', (e['id'], negativa['id']))
        votos = cur.fetchall()

    def migrar(accion, destino, check=True):
        return subprocess.run([sys.executable, '-m', 'alembic', accion, destino], cwd=RAIZ,
                              env={**os.environ, 'DATABASE_URL': TEST_DB}, check=check, capture_output=True, text=True)

    try:
        migrar('downgrade', '0007')
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('SELECT es_rechazo FROM decisiones.opcion_encuesta WHERE id=%s', (no_id,))
            assert cur.fetchone() == (True,)
        alteraciones = [
            ('UPDATE decisiones.voto SET encuesta_id=%s WHERE id=%s', (negativa['id'], votos[0][0]),
             'UPDATE decisiones.voto SET encuesta_id=o.encuesta_id FROM decisiones.opcion_encuesta o WHERE o.id=opcion_id', ()),
            ('UPDATE decisiones.voto SET valor_preferencia=2 WHERE id=%s', (votos[0][0],),
             'UPDATE decisiones.voto SET valor_preferencia=1 WHERE id=%s', (votos[0][0],)),
            ("UPDATE decisiones.encuesta SET criterio_votacion='OTRO' WHERE id=%s", (e['id'],),
             "UPDATE decisiones.encuesta SET criterio_votacion='MAYORIA_SIMPLE' WHERE id=%s", (e['id'],)),
        ]
        # Elegir la encuesta opuesta al voto concreto, sin depender del orden de UUID.
        with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
            cur.execute('SELECT encuesta_id FROM decisiones.voto WHERE id=%s', (votos[0][0],))
            original = cur.fetchone()[0]
        alteraciones[0] = (alteraciones[0][0], (negativa['id'] if original == e['id'] else e['id'], votos[0][0]), *alteraciones[0][2:])
        for sql, params, restaurar, params_restaurar in alteraciones:
            try:
                with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
                    cur.execute(sql, params)
                fallo = migrar('upgrade', '0008', check=False)
                assert fallo.returncode != 0 and '0008:' in fallo.stderr
                with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
                    cur.execute('SELECT version_num FROM plataforma.alembic_version')
                    assert cur.fetchone()[0] == '0007'
            finally:
                with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
                    cur.execute(restaurar, params_restaurar)
        migrar('upgrade', '0008')
    finally:
        migrar('upgrade', 'head')
    org.reingresar()
    assert org.get(raiz+'/encuestas').body == encuestas
    assert org.get(raiz+'/decisiones').body == decisiones
    assert org.get(raiz+'/itinerario').body == itinerario
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        cur.execute('SELECT id,opcion_id,miembro_id,fecha_hora FROM decisiones.voto WHERE id=ANY(%s::uuid[]) ORDER BY id', ([v[0] for v in votos],))
        assert cur.fetchall() == votos
        cur.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema='decisiones' AND ((table_name='voto' AND column_name IN ('encuesta_id','valor_preferencia')) OR (table_name='encuesta' AND column_name='criterio_votacion'))")
        assert cur.fetchone()[0] == 0
