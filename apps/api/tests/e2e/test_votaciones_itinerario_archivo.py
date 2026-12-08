"""Reglas acordadas: resultado automático, participantes y archivo sin deudas."""
from concurrent.futures import ThreadPoolExecutor

from .conftest import viaje_con_grupo


def propuesta(c, vid, titulo='Paseo', **datos):
    r = c.post(f'/viajes/{vid}/propuestas', {'tipo': 'ACTIVIDAD', 'titulo': titulo, 'datos': datos})
    assert r.status_code == 201, r.text
    return r.body


def opcion_con_efecto(e, efecto):
    return next(o['id'] for o in e['opciones'] if o['efecto'] == efecto)


def aprobar(c, vid, p):
    e = c.post(f'/viajes/{vid}/encuestas', {'pregunta': '¿Vamos?', 'propuestaIds': [p['id']]}).body
    r = c.put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {'opcionIds': [opcion_con_efecto(e, 'APROBAR')]})
    assert r.status_code == 200, r.text
    r = c.post(f"/viajes/{vid}/encuestas/{e['id']}/cerrar")
    assert r.status_code == 200, r.text
    return r.body


def test_binaria_aplica_una_vez_asigna_todos_y_reabrir_retira_actividad():
    vid, org, (b,), todos, miembro = viaje_con_grupo(['Org', 'Beto'])
    p = propuesta(b, vid)
    e = aprobar(org, vid, p)
    assert e['resultadoAplicado'] and e['decisionId']
    it = b.get(f'/viajes/{vid}/itinerario').body
    a = it['pendientes'][0]
    assert a['fecha'] is None and a['horaInicio'] is None
    assert set(a['participantes']) == {miembro(c) for c in todos}
    assert a['miParticipacion'] == 'CONFIRMADA'
    assert b.put(f"/viajes/{vid}/itinerario/actividades/{a['id']}/participacion", {'va': False}).status_code == 200
    assert b.get(f'/viajes/{vid}/itinerario').body['pendientes'][0]['miParticipacion'] == 'CANCELADA'
    # El endpoint anterior es idempotente y no crea otra actividad ni decisión.
    assert org.post(f'/viajes/{vid}/decisiones', {'propuestaId': p['id'], 'encuestaId': e['id']}).body['id'] == e['decisionId']
    assert len(org.get(f'/viajes/{vid}/itinerario').body['pendientes']) == 1
    assert org.post(f"/viajes/{vid}/decisiones/{e['decisionId']}/reabrir").status_code == 204
    assert org.get(f'/viajes/{vid}/itinerario').body['pendientes'] == []
    assert org.get(f"/viajes/{vid}/encuestas/{e['id']}").body['estado'] == 'ABIERTA'
    assert b.put(f"/viajes/{vid}/itinerario/actividades/{a['id']}/participacion", {'va': True}).status_code == 409
    assert org.post(f"/viajes/{vid}/encuestas/{e['id']}/cerrar").status_code == 200
    assert len(org.get(f'/viajes/{vid}/itinerario').body['pendientes']) == 1


def test_no_descarta_y_multiple_reemplaza_respuestas_sin_perder_votos_concurrentes():
    vid, org, (b, c), _, _ = viaje_con_grupo(['Org', 'Beto', 'Caro'])
    p = propuesta(org, vid)
    e = org.post(f'/viajes/{vid}/encuestas', {'pregunta': '¿Sí?', 'propuestaIds': [p['id']]}).body
    assert {o['titulo'] for o in e['opciones']} == {'Sí', 'No'}
    assert b.put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {'opcionIds': [o['id'] for o in e['opciones']]}).status_code == 422
    b.put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {'opcionId': opcion_con_efecto(e, 'RECHAZAR')})
    cerrada = org.post(f"/viajes/{vid}/encuestas/{e['id']}/cerrar").body
    assert cerrada['resultadoAplicado'] and cerrada['decisionId'] is None
    assert org.get(f'/viajes/{vid}/propuestas').body[0]['estado'] == 'DESCARTADA'
    assert org.post(f"/viajes/{vid}/encuestas/{e['id']}/reabrir").status_code == 200
    assert org.get(f'/viajes/{vid}/propuestas').body[0]['estado'] == 'EN_VOTACION'
    ps = [propuesta(org, vid, t) for t in ['Museo', 'Cerro', 'Playa']]
    e = org.post(f'/viajes/{vid}/encuestas', {'pregunta': '¿Cuál?', 'propuestaIds': [p['id'] for p in ps], 'modoRespuesta': 'MULTIPLE'}).body
    ids = [o['id'] for o in e['opciones']]
    with ThreadPoolExecutor(2) as pool:
        rs = list(pool.map(lambda item: item[0].put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {'opcionIds': item[1]}), [(b, ids[:2]), (c, [ids[0]])]))
    assert all(r.status_code == 200 for r in rs)
    e2 = b.get(f"/viajes/{vid}/encuestas/{e['id']}").body
    assert e2['totalVotos'] == 2 and [o['votos'] for o in e2['opciones']] == [2, 1, 0]
    assert set(e2['misVotos']) == set(ids[:2])
    b.put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {'opcionIds': [ids[2]]})
    e2 = org.get(f"/viajes/{vid}/encuestas/{e['id']}").body
    assert [o['votos'] for o in e2['opciones']] == [1, 0, 1]
    assert org.post(f"/viajes/{vid}/encuestas/{e['id']}/cerrar").body['estado'] == 'EMPATADA'
    r = org.post(f"/viajes/{vid}/encuestas/{e['id']}/desempatar", {'opcionId': ids[0]})
    assert r.body['resultadoAplicado'] and r.body['decisionId']


def test_actividad_fechada_manual_participantes_y_solapamiento_personal_no_bloqueante():
    vid, org, (b,), todos, miembro = viaje_con_grupo(['Org', 'Beto'])
    p = propuesta(b, vid, fecha='2027-01-11', horaInicio='10:00', duracionEstimadaMin=90)
    aprobar(org, vid, p)
    it = b.get(f'/viajes/{vid}/itinerario').body
    assert not it['pendientes'] and len(it['dias'][0]['actividades']) == 1
    a = it['dias'][0]['actividades'][0]
    r = org.post(f'/viajes/{vid}/itinerario/actividades', {'titulo': 'Museo', 'fecha': '2027-01-11', 'horaInicio': '10:30', 'duracionMin': 60, 'participanteIds': [miembro(org)]})
    assert r.status_code == 201 and r.body['advertencias']
    otro = r.body['actividad']['id']
    # Hay solapamiento del grupo, pero Beto solo está asignado a una actividad.
    assert b.get(f'/viajes/{vid}/itinerario').body['dias'][0]['actividades'][0]['superposicionesPersonales'] == []
    b.put(f'/viajes/{vid}/itinerario/actividades/{otro}/participacion', {'va': True})
    actual = b.get(f'/viajes/{vid}/itinerario').body['dias'][0]['actividades']
    assert actual[0]['superposicionesPersonales'] == [otro]
    assert actual[1]['superposicionesPersonales'] == [a['id']]
    for ids in ([], ['00000000-0000-0000-0000-000000000001']):
        assert org.post(f'/viajes/{vid}/itinerario/actividades', {'titulo': 'Error', 'fecha': '2027-01-11', 'horaInicio': '14:00', 'duracionMin': 60, 'participanteIds': ids}).status_code == 422

    noche = org.post(f'/viajes/{vid}/itinerario/actividades', {'titulo': 'Noche', 'fecha': '2027-01-12', 'horaInicio': '23:00', 'duracionMin': 120}).body['actividad']
    madrugada = org.post(f'/viajes/{vid}/itinerario/actividades', {'titulo': 'Madrugada', 'fecha': '2027-01-13', 'horaInicio': '00:30', 'duracionMin': 60}).body['actividad']
    posteriores = b.get(f'/viajes/{vid}/itinerario').body['dias']
    por_id = {a['id']: a for d in posteriores for a in d['actividades']}
    assert por_id[noche['id']]['superposicionesPersonales'] == [madrugada['id']]
    assert por_id[madrugada['id']]['superposicionesPersonales'] == [noche['id']]


def test_si_falla_planificacion_se_revierte_cierre_y_decision():
    vid, org, _, _, _ = viaje_con_grupo(['Org'])
    # Fecha válida pero fuera del viaje: el cierre no puede dejar una decisión huérfana.
    p = propuesta(org, vid, fecha='2027-02-01', horaInicio='10:00', duracionEstimadaMin=90)
    e = org.post(f'/viajes/{vid}/encuestas', {'pregunta': '¿Vamos?', 'propuestaIds': [p['id']]}).body
    org.put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {'opcionIds': [opcion_con_efecto(e, 'APROBAR')]})
    assert org.post(f"/viajes/{vid}/encuestas/{e['id']}/cerrar").status_code == 422
    assert org.get(f"/viajes/{vid}/encuestas/{e['id']}").body['estado'] == 'ABIERTA'
    assert org.get(f'/viajes/{vid}/decisiones').body == []
    assert org.get(f'/viajes/{vid}/itinerario').body['dias'] == []


def test_transferencia_unica_y_archivo_solo_saldado_y_solo_lectura():
    vid, org, (b,), _, miembro = viaje_con_grupo(['Org', 'Beto'])
    base = f'/viajes/{vid}'
    assert org.post(base + '/abandonar').body['code'] == 'NUCLEO_ULTIMO_ORGANIZADOR'
    assert b.post(base + '/finalizar').status_code == 403
    gasto = {'concepto': 'Cena', 'fecha': '2027-01-11', 'montoTotal': 10000, 'moneda': 'ARS', 'aportes': [{'miembroId': miembro(org), 'monto': 10000}], 'participantes': [miembro(org), miembro(b)]}
    assert org.post(base + '/gastos', gasto).status_code == 201
    assert org.post(base + '/finalizar').body['code'] == 'NUCLEO_DEUDAS_PENDIENTES'
    assert org.post(base + f'/miembros/{miembro(b)}/transferir-organizacion').status_code == 204
    det = org.get(base).body
    assert len([m for m in det['miembros'] if m['rol'] == 'ORGANIZADOR']) == 1
    assert det['yo']['rol'] == 'INTEGRANTE'
    assert org.post(base + '/finalizar').status_code == 403
    assert b.post(base + '/liquidaciones', {'deudorId': miembro(b), 'acreedorId': miembro(org), 'monto': 5000}).status_code == 201
    assert b.post(base + '/finalizar').body['estado'] == 'FINALIZADO'
    assert org.get(base).status_code == 200
    assert b.get('/viajes').body[0]['estado'] == 'FINALIZADO'
    assert org.post(base + '/gastos', gasto).body['code'] == 'NUCLEO_VIAJE_FINALIZADO'
    assert b.post(base + '/itinerario/actividades', {'titulo': 'No', 'fecha': '2027-01-11', 'horaInicio': '10:00', 'duracionMin': 60}).status_code == 409


def test_archivo_y_gasto_concurrentes_no_dejan_deudas_archivadas():
    vid, org, (b,), _, miembro = viaje_con_grupo(['Org', 'Beto'])
    base = f'/viajes/{vid}'
    gasto = {'concepto': 'Concurrente', 'fecha': '2027-01-11', 'montoTotal': 10000, 'moneda': 'ARS', 'aportes': [{'miembroId': miembro(b), 'monto': 10000}], 'participantes': [miembro(org), miembro(b)]}
    with ThreadPoolExecutor(2) as pool:
        f1 = pool.submit(org.post, base + '/finalizar')
        f2 = pool.submit(b.post, base + '/gastos', gasto)
        cerrado, creado = f1.result(), f2.result()
    assert (cerrado.status_code, creado.status_code) in [(200, 409), (409, 201)]
    if cerrado.status_code == 200:
        assert all(s['saldo'] == 0 for s in org.get(base + '/saldos').body['saldos'])


def test_salida_requiere_saldo_cero_tanto_deudor_como_acreedor_y_transferir_no():
    vid, org, (b, c), _, miembro = viaje_con_grupo(['Org', 'Beto', 'Caro'])
    base = f'/viajes/{vid}'
    gasto = {'concepto': 'Cena', 'fecha': '2027-01-11', 'montoTotal': 10000, 'moneda': 'ARS',
             'aportes': [{'miembroId': miembro(org), 'monto': 10000}], 'participantes': [miembro(org), miembro(b)]}
    assert org.post(base + '/gastos', gasto).status_code == 201
    # Caro está en cero y puede salir aunque el grupo todavía tenga deuda.
    assert c.post(base + '/abandonar').status_code == 204
    assert c.get(base).status_code == 404
    assert b.post(base + '/abandonar').body['code'] == 'NUCLEO_SALDO_PENDIENTE'
    assert b.get(base).status_code == 200
    # Transferir con saldo es válido. El anterior organizador sigue en el grupo.
    assert org.post(base + f'/miembros/{miembro(b)}/transferir-organizacion').status_code == 204
    r = org.post(base + '/abandonar')
    assert r.status_code == 409 and r.body['code'] == 'NUCLEO_SALDO_PENDIENTE'
    assert org.get(base).status_code == 200
    assert b.post(base + '/liquidaciones', {'deudorId': miembro(b), 'acreedorId': miembro(org), 'monto': 5000}).status_code == 201
    assert org.post(base + '/abandonar').status_code == 204
    assert org.get(base).status_code == 404
    # La salida conserva los movimientos y el viaje ya se puede archivar.
    assert len(b.get(base + '/gastos').body) == 1
    assert b.post(base + '/finalizar').status_code == 200


def test_salida_y_gasto_concurrentes_no_dejan_saldo_en_quien_salio():
    vid, org, (b,), _, miembro = viaje_con_grupo(['Org', 'Beto'])
    base = f'/viajes/{vid}'
    gasto = {'concepto': 'Concurrente con salida', 'fecha': '2027-01-11', 'montoTotal': 10000, 'moneda': 'ARS',
             'aportes': [{'miembroId': miembro(org), 'monto': 10000}], 'participantes': [miembro(org), miembro(b)]}
    with ThreadPoolExecutor(2) as pool:
        salida = pool.submit(b.post, base + '/abandonar')
        alta = pool.submit(org.post, base + '/gastos', gasto)
        salio, creado = salida.result(), alta.result()
    assert (salio.status_code, creado.status_code) in [(204, 422), (409, 201)]
    if salio.status_code == 204:
        assert all(s['saldo'] == 0 for s in org.get(base + '/saldos').body['saldos'])
        assert b.get(base).status_code == 404
    else:
        assert salio.body['code'] == 'NUCLEO_SALDO_PENDIENTE'
        assert b.get(base).status_code == 200


def test_aplicar_fechas_confirmadas_y_comentar_solo_actividades_del_viaje():
    vid, org, (otro,), _, _ = viaje_con_grupo(['Org', 'Beto'])
    ruta = f'/viajes/{vid}'
    p = org.post(ruta + '/propuestas', {'tipo': 'FECHAS', 'titulo': 'Fin de semana',
                                        'datos': {'desde': '2027-01-12', 'hasta': '2027-01-14'}}).body
    decision = aprobar(org, vid, p)['decisionId']
    aplicar = ruta + f'/decisiones/{decision}/aplicar-fechas'
    assert otro.post(aplicar).status_code == 403
    a = org.post(ruta + '/itinerario/actividades', {'titulo': 'Excursión', 'fecha': '2027-01-11',
                                                    'horaInicio': '09:00', 'duracionMin': 60}).body['actividad']
    rechazo = org.post(aplicar)
    assert rechazo.status_code == 409 and a['titulo'] in rechazo.body['title']
    assert org.get(ruta).body['fechaInicio'] == '2027-01-10'
    comentario = {'objetivoTipo': 'ACTIVIDAD', 'objetivoId': a['id'], 'texto': 'Llevar agua'}
    assert otro.post(ruta + '/comentarios', comentario).status_code == 201
    ajeno, ajeno_org, _, _, _ = viaje_con_grupo(['Otro'])
    assert ajeno_org.post(f'/viajes/{ajeno}/comentarios', comentario).status_code == 404
    assert org.post(ruta + f"/itinerario/actividades/{a['id']}/cancelar").status_code == 204
    assert org.post(aplicar).body['fechaInicio'] == '2027-01-12'
    assert org.post(ruta + '/itinerario/actividades', {'titulo': 'Viejo día', 'fecha': '2027-01-11',
                                                       'horaInicio': '10:00', 'duracionMin': 30}).status_code == 422
    assert org.post(ruta + f'/decisiones/{decision}/reabrir').status_code == 204
    assert org.post(aplicar).status_code == 409
