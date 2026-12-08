"""Catálogos y referencias compartidas con PostgreSQL real (ADR 0014)."""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import psycopg2
import pytest
from psycopg2 import errors

from .conftest import RAIZ, TEST_DB, Cliente, viaje_con_grupo
from .test_votaciones_itinerario_archivo import aprobar

LUGAR = {'nombre': 'Museo del viaje', 'direccion': None, 'latitud': -41.12, 'longitud': -71.31}


def test_ubicacion_reutilizada_y_correccion_compartida_en_propuesta_actividad_y_encuentro():
    vid, org, (b,), _, _ = viaje_con_grupo(['Lugares Org', 'Lugares Beto'])
    raiz = f'/viajes/{vid}'
    lugar = b.post(raiz+'/ubicaciones', LUGAR)
    assert lugar.status_code == 201, lugar.text
    uid = lugar.body['id']
    assert b.post(raiz+'/ubicaciones', LUGAR).body['id'] == uid
    # Una referencia no permite corregir el catálogo mediante una propuesta.
    p = b.post(raiz+'/propuestas', {'tipo': 'ACTIVIDAD', 'titulo': 'Museo',
        'ubicacion': {'id': uid, 'nombre': 'Texto ajeno', 'latitud': 0, 'longitud': 0},
        'datos': {'fecha': '2027-01-11', 'horaInicio': '10:00', 'duracionEstimadaMin': 90}})
    assert p.status_code == 201 and p.body['ubicacion']['nombre'] == LUGAR['nombre']
    aprobar(org, vid, p.body)
    a = b.get(raiz+'/itinerario').body['dias'][0]['actividades'][0]
    assert a['ubicacionId'] == uid and a['ubicacion']['id'] == uid
    punto = org.post(raiz+'/puntos-encuentro', {'actividadId': a['id'], 'nombre': 'Antes del museo',
        'fechaHora': '2027-01-11T09:45:00-03:00', 'ubicacion': {'id': uid}})
    assert punto.status_code == 201 and punto.body['ubicacionId'] == uid
    nuevo = {**LUGAR, 'nombre': 'Museo corregido', 'latitud': -41.13}
    assert b.put(raiz+f'/ubicaciones/{uid}', nuevo).status_code == 403
    assert org.put(raiz+f'/ubicaciones/{uid}', nuevo).status_code == 200
    assert b.get(raiz+'/propuestas').body[0]['ubicacion']['nombre'] == nuevo['nombre']
    assert b.get(raiz+'/itinerario').body['dias'][0]['actividades'][0]['ubicacion']['latitud'] == nuevo['latitud']
    assert b.get(raiz+'/puntos-encuentro').body[0]['ubicacion']['nombre'] == nuevo['nombre']
    assert nuevo['nombre'] in b.get(raiz+'/mapa').text
    assert org.post(raiz+'/finalizar').status_code == 200
    assert org.put(raiz+f'/ubicaciones/{uid}', LUGAR).status_code == 409


def test_ubicaciones_aisladas_y_fk_compuesta_no_admite_otro_viaje():
    vid, org, _, _, _ = viaje_con_grupo(['Ubicacion A'])
    otro_vid, otro, _, _, _ = viaje_con_grupo(['Ubicacion B'])
    lugar = org.post(f'/viajes/{vid}/ubicaciones', LUGAR).body
    otro_lugar = otro.post(f'/viajes/{otro_vid}/ubicaciones', LUGAR).body
    assert lugar['id'] != otro_lugar['id']
    assert org.get(f'/viajes/{otro_vid}/ubicaciones').status_code == 404
    p = org.post(f'/viajes/{vid}/propuestas', {'tipo': 'ACTIVIDAD', 'titulo': 'Ubicación propia', 'ubicacion': {'id': lugar['id']}}).body
    ajena = org.post(f'/viajes/{vid}/propuestas', {'tipo': 'ACTIVIDAD', 'titulo': 'Ajena', 'ubicacion': {'id': otro_lugar['id']}})
    assert ajena.status_code == 404
    assert org.post(f'/viajes/{vid}/propuestas', {'tipo': 'ACTIVIDAD', 'titulo': 'ID inválido', 'ubicacion': {'id': 'x'}}).status_code == 422
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        with pytest.raises(errors.ForeignKeyViolation):
            cur.execute('UPDATE decisiones.propuesta SET ubicacion_id=%s WHERE id=%s', (otro_lugar['id'], p['id']))
        conn.rollback()


def test_creacion_concurrente_reutiliza_lugar_y_no_aproxima_coordenadas():
    vid, org, (b,), _, _ = viaje_con_grupo(['Lugar concurrente Org', 'Lugar concurrente B'])
    with ThreadPoolExecutor(2) as pool:
        rs = list(pool.map(lambda c: c.post(f'/viajes/{vid}/ubicaciones', LUGAR), [org, b]))
    assert all(r.status_code == 201 for r in rs)
    assert rs[0].body['id'] == rs[1].body['id']
    distinto = b.post(f'/viajes/{vid}/ubicaciones', {**LUGAR, 'latitud': -41.120001})
    assert distinto.body['id'] != rs[0].body['id']
    assert len(b.get(f'/viajes/{vid}/ubicaciones').body) == 2
    assert org.put(f"/viajes/{vid}/ubicaciones/{distinto.body['id']}", LUGAR).status_code == 409


def test_catalogos_autenticados_validan_api_y_fk_sin_cambiar_params():
    vid, org, _, _, miembro = viaje_con_grupo(['Catálogos Org'])
    for ruta in ['/monedas', '/categorias-gasto', '/criterios-division']:
        assert Cliente().get(ruta).status_code == 401
        assert org.get(ruta).status_code == 200
    assert {m['codigo'] for m in org.get('/monedas').body} == {'ARS', 'USD', 'EUR', 'BRL', 'CLP', 'UYU'}
    criterios = org.get('/criterios-division').body
    assert {c['codigo'] for c in criterios} == {'IGUALITARIA', 'POR_MONTO', 'POR_PORCENTAJE'}
    assert all(set(c) == {'codigo', 'nombre'} for c in criterios)
    assert org.post('/viajes', {'nombre': 'Moneda inválida', 'monedaBase': 'ZZZ'}).body['code'] == 'FINANZAS_MONEDA_INVALIDA'
    datos = {'concepto': 'Según porcentaje', 'fecha': '2027-01-11', 'montoTotal': 10000, 'moneda': 'ARS',
        'categoria': 'COMIDA', 'aportes': [{'miembroId': miembro(org), 'monto': 10000}],
        'participantes': [miembro(org)], 'criterio': {'tipo': 'POR_PORCENTAJE', 'params': {miembro(org): 100}}}
    r = org.post(f'/viajes/{vid}/gastos', datos)
    assert r.status_code == 201 and r.body['criterio']['params'] == datos['criterio']['params']
    assert org.get(f'/viajes/{vid}/gastos/historial?categoria=COMIDA').body['total'] == 1
    assert org.get(f'/viajes/{vid}/gastos/historial?categoria=NO_EXISTE').body['code'] == 'FINANZAS_CATEGORIA_INVALIDA'
    assert org.post(f'/viajes/{vid}/gastos', {**datos, 'categoria': 'NO_EXISTE'}).body['code'] == 'FINANZAS_CATEGORIA_INVALIDA'
    assert org.post(f'/viajes/{vid}/gastos', {**datos, 'criterio': {'tipo': 'NO_EXISTE', 'params': {}}}).body['code'] == 'FINANZAS_CRITERIO_INVALIDO'
    with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
        for columna in ('moneda', 'categoria'):
            cur.execute('SAVEPOINT invalido')
            with pytest.raises(errors.ForeignKeyViolation):
                cur.execute(f'UPDATE finanzas.gasto SET {columna}=%s WHERE id=%s', ('NO_EXISTE', r.body['id']))
            cur.execute('ROLLBACK TO SAVEPOINT invalido')
        cur.execute('SELECT miembro_id::text,porcentaje FROM finanzas.porcentaje_de_division r JOIN finanzas.division_gasto d ON d.id=r.division_id WHERE d.gasto_id=%s', (r.body['id'],))
        assert dict(cur.fetchall()) == datos['criterio']['params']


def test_0010_migra_copias_exactas_conserva_datos_y_rechaza_parciales_y_monedas_desconocidas():
    vid, org, _, _, _ = viaje_con_grupo(['Migración lugares'])
    ruta = f'/viajes/{vid}'
    p = org.post(ruta+'/propuestas', {'tipo': 'ACTIVIDAD', 'titulo': 'Migrar museo', 'ubicacion': LUGAR,
        'datos': {'fecha': '2027-01-11', 'horaInicio': '10:00', 'duracionEstimadaMin': 90}}).body
    aprobar(org, vid, p)
    a = org.get(ruta+'/itinerario').body['dias'][0]['actividades'][0]
    punto = org.post(ruta+'/puntos-encuentro', {'actividadId': a['id'], 'nombre': 'Reunión',
        'fechaHora': '2027-01-11T09:45:00-03:00', 'ubicacion': LUGAR}).body

    def migrar(accion, destino, check=True):
        return subprocess.run([sys.executable, '-m', 'alembic', accion, destino], cwd=RAIZ,
            env={**os.environ, 'DATABASE_URL': TEST_DB}, check=check, capture_output=True, text=True)

    try:
        migrar('downgrade', '0009')
        for query, params, restaurar, valores in [
            ('UPDATE nucleo.viaje SET moneda_base=%s WHERE id=%s', ('ZZZ', vid), 'UPDATE nucleo.viaje SET moneda_base=%s WHERE id=%s', ('ARS', vid)),
            ('UPDATE decisiones.propuesta SET ubic_nombre=NULL WHERE id=%s', (p['id'],), 'UPDATE decisiones.propuesta SET ubic_nombre=%s WHERE id=%s', (LUGAR['nombre'], p['id'])),
        ]:
            try:
                with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
                    cur.execute(query, params)
                fallo = migrar('upgrade', '0010', check=False)
                assert fallo.returncode != 0 and '0010:' in fallo.stderr
            finally:
                with psycopg2.connect(TEST_DB) as conn, conn.cursor() as cur:
                    cur.execute(restaurar, valores)
        migrar('upgrade', 'head')
    finally:
        migrar('upgrade', 'head')
    org.reingresar()
    propuesta = org.get(ruta+'/propuestas').body[0]
    actividad = org.get(ruta+'/itinerario').body['dias'][0]['actividades'][0]
    encuentro = org.get(ruta+'/puntos-encuentro').body[0]
    assert [propuesta['id'], actividad['id'], encuentro['id']] == [p['id'], a['id'], punto['id']]
    assert propuesta['ubicacionId'] == actividad['ubicacionId'] == encuentro['ubicacionId']
    for u in [propuesta['ubicacion'], actividad['ubicacion'], encuentro['ubicacion']]:
        assert {k: v for k,v in u.items() if k != 'id'} == LUGAR
    assert len(org.get(ruta+'/ubicaciones').body) == 1
