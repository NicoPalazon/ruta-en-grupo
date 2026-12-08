"""Retiro real de funciones y migración de datos existentes, ADR 0012."""
from __future__ import annotations

import os
import subprocess
import sys
from uuid import uuid4

import httpx
import psycopg2

from .conftest import BASE, RAIZ, TEST_DB, viaje_con_grupo


def test_preferencias_y_presupuesto_general_retirados_de_api():
    vid, org, (miembro,), _, _ = viaje_con_grupo(['Alcance Org', 'Alcance Integrante'])
    ruta = f'/viajes/{vid}'
    assert miembro.put(ruta+'/yo/presupuesto', {'presupuestoPersonalMaximo': 1000}).status_code == 404
    assert miembro.post(ruta+'/yo/disponibilidad', {'desde': '2027-01-11', 'hasta': '2027-01-13'}).status_code == 404
    assert miembro.delete(ruta+f'/yo/disponibilidad/{uuid4()}').status_code == 404
    assert org.get(ruta+'/disponibilidad').status_code == 404
    paths = httpx.get(BASE+'/api/openapi.json').json()['paths']
    assert not any('disponibilidad' in p or 'presupuesto' in p for p in paths)
    detalle = miembro.get(ruta).body
    assert all('presupuestoPersonalMaximo' not in m for m in detalle['miembros'])

    assert miembro.get(ruta+'/presupuesto').status_code == 404
    assert org.put(ruta+'/presupuesto', {'montoObjetivo': 500000}).status_code == 404
    # Votar fechas del viaje sigue siendo un concepto distinto de disponibilidad.
    propuesta = miembro.post(ruta+'/propuestas', {
        'tipo': 'FECHAS', 'titulo': 'Fechas de enero',
        'datos': {'desde': '2027-01-10', 'hasta': '2027-01-15'},
    })
    assert propuesta.status_code == 201 and propuesta.body['tipo'] == 'FECHAS'


def test_0007_retira_solo_preferencias_y_conserva_viaje_y_finanzas():
    vid, org, _, _, miembro_de = viaje_con_grupo(['Migracion Org', 'Migracion Integrante'])
    ruta = f'/viajes/{vid}'
    mid = miembro_de(org)
    gasto = org.post(ruta+'/gastos', {
        'concepto': 'Gasto previo a migración', 'fecha': '2027-01-11',
        'montoTotal': 10000, 'moneda': 'ARS',
        'aportes': [{'miembroId': mid, 'monto': 10000}], 'participantes': [mid],
    })
    assert gasto.status_code == 201
    antes = org.get(ruta).body
    saldos = org.get(ruta+'/saldos').body
    env = {**os.environ, 'DATABASE_URL': TEST_DB}

    def migrar(destino):
        subprocess.run([sys.executable, '-m', 'alembic', *destino], cwd=RAIZ, env=env,
                       check=True, capture_output=True, text=True)

    try:
        migrar(['downgrade', '0006'])
        with psycopg2.connect(TEST_DB) as conexion, conexion.cursor() as cur:
            cur.execute('UPDATE nucleo.miembro_viaje SET presupuesto_personal_maximo=123456 WHERE id=%s', (mid,))
            cur.execute("INSERT INTO finanzas.presupuesto_viaje (viaje_id,monto_objetivo,moneda_base) VALUES (%s,500000,'ARS')", (vid,))
            cur.execute("INSERT INTO nucleo.disponibilidad (id,miembro_id,desde,hasta,preferencia) VALUES (%s,%s,'2027-01-11','2027-01-12','PUEDO')", (str(uuid4()),mid))
        migrar(['upgrade', '0007'])
        with psycopg2.connect(TEST_DB) as conexion, conexion.cursor() as cur:
            cur.execute('SELECT version_num FROM plataforma.alembic_version')
            assert cur.fetchone()[0] == '0007'
            cur.execute('SELECT monto_objetivo FROM finanzas.presupuesto_viaje WHERE viaje_id=%s', (vid,))
            assert cur.fetchone()[0] == 500000
    finally:
        # Mantener la base aislada de pruebas en head aunque falle la preparación.
        migrar(['upgrade', 'head'])
    org.reingresar()
    with psycopg2.connect(TEST_DB) as conexion, conexion.cursor() as cur:
        cur.execute("SELECT to_regclass('nucleo.disponibilidad')")
        assert cur.fetchone()[0] is None
        cur.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema='nucleo' AND table_name='miembro_viaje' AND column_name='presupuesto_personal_maximo'")
        assert cur.fetchone()[0] == 0
    assert org.get(ruta).body == antes
    assert org.get(ruta+'/saldos').body == saldos
    assert org.get(ruta+f"/gastos/{gasto.body['id']}").body == gasto.body
