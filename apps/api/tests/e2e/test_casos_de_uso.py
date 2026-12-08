"""E2E de los casos de uso centrales contra la API real (PostgreSQL)."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import psycopg2
import pytest

from .conftest import Cliente, sql, viaje_con_grupo

# ---------------- Identidad y Núcleo ----------------

def test_crear_viaje_invitar_aceptar_N1_a_N4():
    org, beto, intruso = Cliente.registrar("Ana"), Cliente.registrar("Beto"), Cliente.registrar("Intruso")
    assert Cliente().get("/viajes").status_code == 401

    v = org.post("/viajes", {"nombre": "Mendoza", "monedaBase": "ARS", "fechaInicio": "2027-03-01", "fechaFin": "2027-03-05"})
    assert v.status_code == 201 and v.body["yo"]["rol"] == "ORGANIZADOR"
    vid = v.body["id"]
    assert intruso.get(f"/viajes/{vid}").status_code == 404  # no se filtra la existencia

    inv = org.post(f"/viajes/{vid}/enlace-invitacion")
    assert inv.status_code == 201
    publico = Cliente().get(f"/invitaciones/{inv.body['token']}")
    assert publico.body["viaje"]["nombre"] == "Mendoza" and publico.body["vigente"]

    ruta_ingreso = f"/invitaciones/{inv.body['token']}/aceptar"
    ingreso = beto.post(ruta_ingreso)
    assert ingreso.status_code == 200
    assert beto.post(ruta_ingreso).body == ingreso.body
    assert beto.post(f"/viajes/{vid}/enlace-invitacion").body["code"] == "PERMISO_SOLO_ORGANIZADOR"

    assert len(org.get(f"/viajes/{vid}").body["miembros"]) == 2
    assert org.post(f"/viajes/{vid}/abandonar").body["code"] == "NUCLEO_ULTIMO_ORGANIZADOR"
    mis = beto.get("/viajes").body[0]
    assert (mis["nombre"], mis["miRol"], mis["cantidadMiembros"]) == ("Mendoza", "INTEGRANTE", 2)


def test_validacion_de_entrada_problem_json():
    c = Cliente.registrar("Val")
    r = c.post("/viajes", {"nombre": "", "fechaInicio": "2027-01-10", "fechaFin": "2027-01-01"})
    assert r.status_code == 422 and r.body["code"] == "ENTRADA_INVALIDA" and r.body["errores"]
    assert r.headers["content-type"].startswith("application/problem+json")


# ---------------- CU1 ----------------

def test_CU1_propuestas_votacion_empate_desempate_decision():
    vid, org, (b, c, d), _, _ = viaje_con_grupo(["Org", "B", "C", "D"])
    p1 = b.post(f"/viajes/{vid}/propuestas", {
        "tipo": "ALOJAMIENTO", "titulo": "Cabaña en el lago", "enlaceReferencia": "https://example.com/cabana", "costoEstimado": 5_000_000,
        "ubicacion": {"nombre": "Lago Gutiérrez", "latitud": -41.17, "longitud": -71.41},
        "datos": {"capacidad": 6, "precioTotal": 5_000_000, "cantidadNoches": 5}})
    assert p1.status_code == 201, p1.text
    assert p1.body["resumen"] == "Alojamiento: Cabaña en el lago, 5 noches"
    p2 = c.post(f"/viajes/{vid}/propuestas", {"tipo": "ALOJAMIENTO", "titulo": "Hostel centro", "costoEstimado": 3_000_000,
                                              "ubicacion": {"nombre": "Centro", "latitud": -41.13, "longitud": -71.3}})

    mal = c.post(f"/viajes/{vid}/propuestas", {"tipo": "TRANSPORTE", "titulo": "Bus", "ubicacion": {"nombre": "x", "latitud": 0, "longitud": 0}})
    assert mal.body["code"] == "DECISIONES_UBICACION_NO_ADMITIDA"
    assert c.patch(f"/viajes/{vid}/propuestas/{p1.body['id']}", {"titulo": "hack"}).body["code"] == "DECISIONES_SOLO_AUTOR"

    assert d.post(f"/viajes/{vid}/comentarios", {"objetivoTipo": "PROPUESTA", "objetivoId": p1.body["id"], "texto": "¿Tiene parrilla?"}).status_code == 201
    assert len(org.get(f"/viajes/{vid}/comentarios?objetivoTipo=PROPUESTA&objetivoId={p1.body['id']}").body) == 1

    assert org.post(f"/viajes/{vid}/encuestas", {"pregunta": "¿Dónde?", "propuestaIds": []}).status_code == 422
    assert b.post(f"/viajes/{vid}/encuestas", {"pregunta": "¿Dónde?", "propuestaIds": [p1.body["id"], p2.body["id"]]}).status_code == 403

    e = org.post(f"/viajes/{vid}/encuestas", {"pregunta": "¿Dónde dormimos?", "propuestaIds": [p1.body["id"], p2.body["id"]]})
    assert e.status_code == 201
    eid = e.body["id"]
    o1 = next(o for o in e.body["opciones"] if o["propuestaId"] == p1.body["id"])
    o2 = next(o for o in e.body["opciones"] if o["propuestaId"] == p2.body["id"])
    b.put(f"/viajes/{vid}/encuestas/{eid}/voto", {"opcionId": o1["id"]})
    c.put(f"/viajes/{vid}/encuestas/{eid}/voto", {"opcionId": o2["id"]})
    d.put(f"/viajes/{vid}/encuestas/{eid}/voto", {"opcionId": o1["id"]})
    cambio = d.put(f"/viajes/{vid}/encuestas/{eid}/voto", {"opcionId": o2["id"]}).body  # D2: reemplaza
    assert cambio["totalVotos"] == 3 and cambio["miVoto"] == o2["id"]
    org.put(f"/viajes/{vid}/encuestas/{eid}/voto", {"opcionId": o1["id"]})

    cerrada = org.post(f"/viajes/{vid}/encuestas/{eid}/cerrar").body
    assert cerrada["estado"] == "EMPATADA" and sorted(cerrada["opcionesEmpatadas"]) == sorted([o1["id"], o2["id"]])
    assert b.put(f"/viajes/{vid}/encuestas/{eid}/voto", {"opcionId": o2["id"]}).body["code"] == "DECISIONES_ENCUESTA_CERRADA"
    assert org.post(f"/viajes/{vid}/decisiones", {"propuestaId": p1.body["id"], "encuestaId": eid}).body["code"] == "DECISIONES_EMPATE_PENDIENTE"

    des = org.post(f"/viajes/{vid}/encuestas/{eid}/desempatar", {"opcionId": o1["id"]}).body
    assert des["estado"] == "CERRADA" and des["propuestaGanadoraId"] == p1.body["id"]
    assert org.post(f"/viajes/{vid}/decisiones", {"propuestaId": p2.body["id"], "encuestaId": eid}).body["code"] == "DECISIONES_NO_ES_GANADORA"

    dec = org.post(f"/viajes/{vid}/decisiones", {"propuestaId": p1.body["id"], "encuestaId": eid})
    assert dec.status_code == 201
    estados = {p["id"]: p["estado"] for p in b.get(f"/viajes/{vid}/propuestas").body}
    assert estados[p1.body["id"]] == "DECIDIDA" and estados[p2.body["id"]] == "ABIERTA"

    assert org.post(f"/viajes/{vid}/decisiones/{dec.body['id']}/reabrir").status_code == 204
    re = org.get(f"/viajes/{vid}/encuestas/{eid}").body
    assert re["estado"] == "ABIERTA" and re["totalVotos"] == 4


def test_CU1_cierre_por_fecha_y_rechazo_de_confirmacion_directa():
    vid, org, (b,), _, _ = viaje_con_grupo(["Org2", "B2"])
    a = org.post(f"/viajes/{vid}/propuestas", {"tipo": "FECHAS", "titulo": "Finde largo", "datos": {"desde": "2027-01-10", "hasta": "2027-01-12"}})
    assert a.body["resumen"] == "Fechas: 2027-01-10 al 2027-01-12 (3 días)"
    s = org.post(f"/viajes/{vid}/propuestas", {"tipo": "FECHAS", "titulo": "Semana", "datos": {"desde": "2027-01-10", "hasta": "2027-01-15"}})
    cierre = (datetime.now(UTC) + timedelta(seconds=1.5)).isoformat()
    e = org.post(f"/viajes/{vid}/encuestas", {"pregunta": "¿Cuándo?", "propuestaIds": [a.body["id"], s.body["id"]], "fechaCierre": cierre}).body
    b.put(f"/viajes/{vid}/encuestas/{e['id']}/voto", {"opcionId": next(o["id"] for o in e["opciones"] if o["propuestaId"] == s.body["id"])})
    time.sleep(1.7)
    leida = org.get(f"/viajes/{vid}/encuestas/{e['id']}").body
    assert leida["estado"] == "CERRADA" and leida["propuestaGanadoraId"] == s.body["id"]

    unica = org.post(f"/viajes/{vid}/propuestas", {"tipo": "DESTINO", "titulo": "Bariloche", "datos": {"nombreDestino": "Bariloche"}})
    d = org.post(f"/viajes/{vid}/decisiones", {"propuestaId": unica.body["id"]})
    assert d.body["code"] == "DECISIONES_VOTACION_REQUERIDA"


# ---------------- CU2 ----------------

def test_CU2_cena_de_100_mil_que_pagan_2_y_se_divide_entre_5():
    vid, org, resto, todos, miembro_de = viaje_con_grupo(["P1", "P2", "P3", "P4", "P5"])
    ids = [miembro_de(c) for c in todos]
    g = org.post(f"/viajes/{vid}/gastos", {"concepto": "Cena", "fecha": "2027-01-11", "montoTotal": 10_000_000, "moneda": "ARS", "categoria": "COMIDA",
                                           "aportes": [{"miembroId": ids[0], "monto": 6_000_000}, {"miembroId": ids[1], "monto": 4_000_000}],
                                           "participantes": ids})
    assert g.status_code == 201, g.text
    assert len(g.body["aportes"]) == 2 and len(g.body["partes"]) == 5

    s = resto[2].get(f"/viajes/{vid}/saldos").body
    saldo = {x["miembroId"]: x["saldo"] for x in s["saldos"]}
    assert [saldo[ids[0]], saldo[ids[1]], saldo[ids[2]]] == [4_000_000, 2_000_000, -2_000_000]
    assert sum(saldo.values()) == 0  # F5
    assert len(s["deudasSugeridas"]) <= 4
    assert s["miBalance"][0]["monto"] == -2_000_000

    for d in s["deudasSugeridas"]:  # Saldando deudas
        deudor = todos[ids.index(d["deudorId"])]
        assert deudor.post(f"/viajes/{vid}/liquidaciones", {"deudorId": d["deudorId"], "acreedorId": d["acreedorId"], "monto": d["monto"]}).status_code == 201
    fin = org.get(f"/viajes/{vid}/saldos").body
    assert all(x["saldo"] == 0 for x in fin["saldos"]) and fin["deudasSugeridas"] == []


def test_CU2_excepciones_criterios_idempotencia():
    vid, org, resto, todos, miembro_de = viaje_con_grupo(["Q1", "Q2", "Q3"])
    a, b, c = [miembro_de(x) for x in todos]
    base = {"concepto": "Nafta", "fecha": "2027-01-10", "moneda": "ARS", "categoria": "TRANSPORTE"}

    r1 = org.post(f"/viajes/{vid}/gastos", {**base, "montoTotal": 1000, "aportes": [{"miembroId": a, "monto": 900}], "participantes": [a, b]})
    assert r1.status_code == 422 and r1.body["code"] == "FINANZAS_DISTRIBUCION_INVALIDA" and r1.body["diferencia"] == 100
    r2 = org.post(f"/viajes/{vid}/gastos", {**base, "montoTotal": 1000, "aportes": [{"miembroId": a, "monto": 1000}], "participantes": [a, b],
                                            "criterio": {"tipo": "POR_MONTO", "params": {a: 500, b: 400}}})
    assert r2.body["code"] == "FINANZAS_CRITERIO_INVALIDO"
    ajeno = "01900000-0000-7000-8000-000000000000"
    assert org.post(f"/viajes/{vid}/gastos", {**base, "montoTotal": 1000, "aportes": [{"miembroId": a, "monto": 1000}], "participantes": [a, ajeno]}).body["code"] == "FINANZAS_MIEMBRO_AJENO"
    assert org.post(f"/viajes/{vid}/gastos", {**base, "moneda": "USD", "montoTotal": 1000, "aportes": [{"miembroId": a, "monto": 1000}], "participantes": [a]}).body["code"] == "FINANZAS_MONEDA_DISTINTA"

    pct = org.post(f"/viajes/{vid}/gastos", {**base, "montoTotal": 10001, "aportes": [{"miembroId": a, "monto": 10001}], "participantes": [a, b, c],
                                             "criterio": {"tipo": "POR_PORCENTAJE", "params": {a: 50, b: 25, c: 25}}}).body
    assert sum(p["monto"] for p in pct["partes"]) == 10001
    partes = org.post(f"/viajes/{vid}/gastos", {**base, "montoTotal": 300, "aportes": [{"miembroId": c, "monto": 300}], "participantes": [a, b],
                                                "criterio": {"tipo": "POR_MONTO", "params": {a: 200, b: 100}}}).body
    assert {(p["miembroId"], p["monto"]) for p in partes["partes"]} == {(a, 200), (b, 100)}

    body = {**base, "concepto": "Peaje", "montoTotal": 500, "aportes": [{"miembroId": a, "monto": 500}], "participantes": [a, b, c]}
    i1 = org.post(f"/viajes/{vid}/gastos", body, {"idempotency-key": "abc-123"}).body
    i2 = org.post(f"/viajes/{vid}/gastos", body, {"idempotency-key": "abc-123"}).body
    assert i1["id"] == i2["id"]
    assert len([g for g in org.get(f"/viajes/{vid}/gastos").body if g["concepto"] == "Peaje"]) == 1

    assert resto[0].delete(f"/viajes/{vid}/gastos/{pct['id']}").body["code"] == "FINANZAS_GASTO_AJENO"



def test_CU2_la_base_rechaza_un_gasto_descuadrado():
    vid, org, _, _, miembro_de = viaje_con_grupo(["DB1"])
    m = miembro_de(org)
    g = org.post(f"/viajes/{vid}/gastos", {"concepto": "x", "fecha": "2027-01-10", "moneda": "ARS", "montoTotal": 100,
                                           "aportes": [{"miembroId": m, "monto": 100}], "participantes": [m]}).body
    with pytest.raises(psycopg2.Error, match="FINANZAS_DISTRIBUCION_INVALIDA"):
        sql("UPDATE finanzas.gasto SET monto_total = 999 WHERE id = %s", (g["id"],))


# ---------------- CU4 ----------------

def test_CU4_decision_a_actividad_superposicion_periodo_mapa():
    vid, org, (i2,), _, _ = viaje_con_grupo(["I1", "I2"])
    p = i2.post(f"/viajes/{vid}/propuestas", {"tipo": "ACTIVIDAD", "titulo": "Cerro Catedral",
                                              "ubicacion": {"nombre": "Cerro Catedral", "latitud": -41.17, "longitud": -71.44},
                                              "datos": {"categoria": "PASEO", "duracionEstimadaMin": 240}}).body
    i2.post(f"/viajes/{vid}/propuestas", {"tipo": "ACTIVIDAD", "titulo": "Kayak", "ubicacion": {"nombre": "Lago", "latitud": -41.1, "longitud": -71.4}})

    encuesta = org.post(f"/viajes/{vid}/encuestas", {"pregunta": "¿Vamos?", "propuestaIds": [p["id"]]}).body
    org.put(f"/viajes/{vid}/encuestas/{encuesta['id']}/voto", {"opcionIds": [next(o["id"] for o in encuesta["opciones"] if o["efecto"] == "APROBAR")]})
    cerrada = org.post(f"/viajes/{vid}/encuestas/{encuesta['id']}/cerrar").body
    dec = {"id": cerrada["decisionId"]}
    pendiente = org.get(f"/viajes/{vid}/itinerario").body["pendientes"][0]
    a1 = org.put(f"/viajes/{vid}/itinerario/actividades/{pendiente['id']}/horario", {"fecha": "2027-01-11", "horaInicio": "10:00", "duracionMin": 240})
    assert a1.status_code == 200, a1.text
    assert a1.body["actividad"]["titulo"] == "Cerro Catedral" and a1.body["actividad"]["ubicacion"]["nombre"] == "Cerro Catedral"
    assert a1.body["advertencias"] == []
    assert org.post(f"/viajes/{vid}/itinerario/actividades", {"fecha": "2027-01-12", "horaInicio": "10:00", "duracionMin": 60, "decisionId": dec["id"]}).body["code"] == "PLANIFICACION_DECISION_YA_PLANIFICADA"

    a2 = org.post(f"/viajes/{vid}/itinerario/actividades", {"fecha": "2027-01-11", "titulo": "Almuerzo", "horaInicio": "13:00", "duracionMin": 90,
                                                            "ubicacion": {"nombre": "Refugio", "latitud": -41.18, "longitud": -71.45}})
    assert a2.status_code == 201 and a2.body["advertencias"][0]["code"] == "PLANIFICACION_SUPERPOSICION_HORARIA"
    assert org.post(f"/viajes/{vid}/itinerario/actividades", {"fecha": "2027-02-01", "titulo": "x", "horaInicio": "10:00", "duracionMin": 30}).body["code"] == "PLANIFICACION_DIA_FUERA_DEL_VIAJE"
    assert i2.post(f"/viajes/{vid}/itinerario/actividades", {"fecha": "2027-01-11", "titulo": "x", "horaInicio": "08:00", "duracionMin": 30}).status_code == 403

    rep = org.put(f"/viajes/{vid}/itinerario/actividades/{a2.body['actividad']['id']}/horario", {"fecha": "2027-01-11", "horaInicio": "08:00"}).body
    assert rep["advertencias"] == []
    i2.put(f"/viajes/{vid}/itinerario/actividades/{a1.body['actividad']['id']}/participacion", {"va": True})
    ag = i2.get(f"/viajes/{vid}/itinerario/agenda?fecha=2027-01-11").body
    assert [x["titulo"] for x in ag["actividades"]] == ["Almuerzo", "Cerro Catedral"]
    assert ag["actividades"][1]["miParticipacion"] == "CONFIRMADA"
    assert org.put(f"/viajes/{vid}/itinerario/dias/2027-01-11/orden", {"actividadIds": []}).status_code == 404

    res = org.post(f"/viajes/{vid}/reservas", {"tipo": "ENTRADA", "proveedor": "Catedral Alta Patagonia", "fechaReserva": "2027-01-02",
                                               "importe": 2_500_000, "moneda": "ARS", "actividadId": a1.body["actividad"]["id"]})
    assert res.status_code == 201
    org.post(f"/viajes/{vid}/reservas/{res.body['id']}/confirmar")
    t = org.post(f"/viajes/{vid}/tareas", {"titulo": "Comprar pases", "fechaLimite": "2027-01-05"}).body
    org.put(f"/viajes/{vid}/tareas/{t['id']}/responsable", {"responsableId": org.get(f"/viajes/{vid}").body["miembros"][1]["id"]})
    assert i2.post(f"/viajes/{vid}/tareas/{t['id']}/completar").body["estado"] == "COMPLETADA"
    org.post(f"/viajes/{vid}/puntos-encuentro", {"actividadId": a1.body["actividad"]["id"], "nombre": "Base del cerro", "fechaHora": "2027-01-11T09:30:00Z",
                                                 "ubicacion": {"nombre": "Base", "latitud": -41.16, "longitud": -71.43}})

    mapa = i2.get(f"/viajes/{vid}/mapa").body
    capas = {f"{f['properties']['capa']}:{f['properties']['estado']}" for f in mapa["features"]}
    assert {"ACTIVIDAD:CONFIRMADO", "PROPUESTA:PROPUESTO", "PROPUESTA:CONFIRMADO", "PUNTO_ENCUENTRO:CONFIRMADO"} <= capas
    assert mapa["recorridos"][0]["coordenadas"] == [[-71.45, -41.18], [-71.44, -41.17]]
