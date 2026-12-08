from operator import itemgetter

from .conftest import viaje_con_grupo


def test_simplificacion_se_comparte_conserva_saldos_y_liquida_en_el_minimo():
    vid, org, resto, todos, miembro_de = viaje_con_grupo(["Min A", "Min B", "Min C", "Min D", "Min E"])
    ruta = f"/viajes/{vid}"
    ids = [miembro_de(c) for c in todos]
    # Saldos -800, -500, -500, +1000, +800: cuatro pagos greedy, tres óptimos.
    r = org.post(ruta + "/gastos", {"concepto": "Ejemplo mínimo", "fecha": "2027-01-11", "montoTotal": 1800,
        "moneda": "ARS", "aportes": [{"miembroId": ids[3], "monto": 1000}, {"miembroId": ids[4], "monto": 800}],
        "participantes": ids[:3], "criterio": {"tipo": "POR_MONTO", "params": dict(zip(ids[:3], [800, 500, 500], strict=True))}})
    assert r.status_code == 201, r.text
    antes = org.get(ruta + "/saldos").body
    assert not antes["minimoGarantizado"] and len(antes["deudasSugeridas"]) == 4
    assert resto[0].put(ruta + "/saldos/simplificacion", {"habilitada": True}).status_code == 403
    assert org.put(ruta + "/saldos/simplificacion", {"habilitada": True}).status_code == 200
    despues = resto[0].get(ruta + "/saldos").body
    por_miembro = itemgetter("miembroId")
    assert sorted(despues["saldos"], key=por_miembro) == sorted(antes["saldos"], key=por_miembro)
    assert despues["minimoGarantizado"]
    assert len(despues["deudasSugeridas"]) == 3
    for pago in despues["deudasSugeridas"]:
        assert org.post(ruta + "/liquidaciones", pago).status_code == 201
    assert not any(s["saldo"] for s in org.get(ruta + "/saldos").body["saldos"])
    # Un movimiento nuevo se refleja sin volver a activar la opción.
    assert org.post(ruta + "/gastos", {"concepto": "Nuevo", "fecha": "2027-01-12", "montoTotal": 100,
        "moneda": "ARS", "aportes": [{"miembroId": ids[0], "monto": 100}], "participantes": ids[:2]}).status_code == 201
    nuevo = resto[0].get(ruta + "/saldos").body
    assert nuevo["simplificacionHabilitada"] and len(nuevo["deudasSugeridas"]) == 1
    assert org.put(ruta + "/saldos/simplificacion", {"habilitada": False}).status_code == 200
    assert not resto[0].get(ruta + "/saldos").body["minimoGarantizado"]


def test_un_encuentro_por_actividad_del_mismo_viaje_permisos_y_cancelacion():
    vid, org, (miembro,), _, _ = viaje_con_grupo(["Encuentro Org", "Encuentro Miembro"])
    ajeno_id, ajeno, _, _, _ = viaje_con_grupo(["Encuentro Ajeno"])
    ruta = f"/viajes/{vid}"
    a = org.post(ruta + "/itinerario/actividades", {"titulo": "Kayak", "fecha": "2027-01-11", "horaInicio": "10:00", "duracionMin": 60}).body["actividad"]
    a_ajena = ajeno.post(f"/viajes/{ajeno_id}/itinerario/actividades", {"titulo": "Otra", "fecha": "2027-01-11", "horaInicio": "10:00", "duracionMin": 60}).body["actividad"]
    datos = {"actividadId": a["id"], "nombre": "Entrada del muelle", "fechaHora": "2027-01-11T09:30:00Z",
             "ubicacion": {"nombre": "Muelle", "latitud": -41.1, "longitud": -71.4}}
    sin_actividad = {k: v for k, v in datos.items() if k != "actividadId"}
    assert org.post(ruta + "/puntos-encuentro", sin_actividad).status_code == 422
    assert miembro.post(ruta + "/puntos-encuentro", datos).status_code == 403
    assert org.post(ruta + "/puntos-encuentro", {**datos, "actividadId": a_ajena["id"]}).status_code == 404
    r = org.post(ruta + "/puntos-encuentro", datos)
    assert r.status_code == 201, r.text
    punto = r.body
    assert punto["actividadId"] == a["id"]
    assert org.post(ruta + "/puntos-encuentro", datos).status_code == 409
    assert miembro.get(ruta + "/puntos-encuentro").body[0]["actividadId"] == a["id"]
    assert miembro.put(ruta + f"/puntos-encuentro/{punto['id']}", {**datos, "nombre": "Cambio"}).status_code == 403
    assert org.put(ruta + f"/puntos-encuentro/{punto['id']}", {**datos, "nombre": "Puerta norte"}).body["nombre"] == "Puerta norte"
    assert org.delete(ruta + f"/puntos-encuentro/{punto['id']}").status_code == 204
    assert org.post(ruta + "/puntos-encuentro", datos).body["id"] == punto["id"]
    assert org.post(ruta + f"/itinerario/actividades/{a['id']}/cancelar").status_code == 204
    assert miembro.get(ruta + "/puntos-encuentro").body == []
    assert not any(f["properties"]["capa"] == "PUNTO_ENCUENTRO" for f in miembro.get(ruta + "/mapa").body["features"])
    assert org.post(ruta + "/puntos-encuentro", datos).status_code == 409
