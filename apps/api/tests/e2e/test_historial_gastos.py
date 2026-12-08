"""Consulta personal paginada contra FastAPI y PostgreSQL reales (CU2)."""

from .conftest import Cliente, viaje_con_grupo


def registrar(cliente, ruta, concepto, pagadores, participantes, fecha="2027-01-11", categoria="COMIDA"):
    r = cliente.post(ruta + "/gastos", {
        "concepto": concepto, "fecha": fecha, "moneda": "ARS", "categoria": categoria,
        "montoTotal": sum(monto for _, monto in pagadores),
        "aportes": [{"miembroId": miembro, "monto": monto} for miembro, monto in pagadores],
        "participantes": participantes,
    })
    assert r.status_code == 201, r.text
    return r.body


def test_historial_personal_no_confunde_autoria_pago_y_participacion():
    vid, org, (b, c), _, miembro = viaje_con_grupo(["Hist Org", "Hist B", "Hist C"])
    a_id, b_id, c_id = miembro(org), miembro(b), miembro(c)
    ruta = f"/viajes/{vid}"
    pagado = registrar(org, ruta, "B pagó sin consumir", [(b_id, 1000)], [c_id])
    participado = registrar(org, ruta, "B consumió sin pagar", [(a_id, 900)], [b_id, c_id])
    ambos = registrar(org, ruta, "Varios pagadores", [(a_id, 300), (b_id, 300)], [a_id, b_id, c_id])
    solo_autor = registrar(b, ruta, "B solo lo cargó", [(a_id, 800)], [c_id])
    registrar(org, ruta, "Comida ajena", [(a_id, 500)], [c_id])
    r = b.get(ruta + "/gastos/historial")
    assert r.status_code == 200, r.text
    assert r.body["total"] == 3
    assert {g["id"] for g in r.body["items"]} == {pagado["id"], participado["id"], ambos["id"]}
    assert b.get(ruta + "/gastos/historial?vista=todos").body["total"] == 5
    # El servidor obtiene "yo" del token/membresía, no de un parámetro manipulable.
    assert b.get(ruta + f"/gastos/historial?miembroId={a_id}").body["total"] == 3
    assert org.get(ruta + "/gastos/historial").body["total"] == 4
    assert b.delete(ruta + f"/gastos/{pagado['id']}").status_code == 403
    assert b.post(ruta + "/liquidaciones", {"deudorId": a_id, "acreedorId": c_id, "monto": 100}).status_code == 403
    assert b.delete(ruta + f"/gastos/{solo_autor['id']}").status_code == 204
    assert b.get(ruta + "/gastos/historial?vista=todos").body["total"] == 4
    assert Cliente().get(ruta + "/gastos/historial").status_code == 401
    intruso = Cliente.registrar("Hist Intruso")
    assert intruso.get(ruta + "/gastos/historial?vista=todos").status_code == 404
    vid2, org2, _, _, miembro2 = viaje_con_grupo(["Otro viaje"])
    registrar(org2, f"/viajes/{vid2}", "No filtrar a otro viaje", [(miembro2(org2), 1000)], [miembro2(org2)])
    assert org.get(ruta + "/gastos/historial?vista=todos").body["total"] == 4


def test_historial_paginas_filtros_y_saldo_independiente_de_pagina():
    vid, org, (b,), _, miembro = viaje_con_grupo(["Pag Org", "Pag B"])
    a_id, b_id = miembro(org), miembro(b)
    ruta = f"/viajes/{vid}"
    ids = []
    for n in range(27):
        g = registrar(org, ruta, f"Cena {n:02}", [(a_id, 1000)], [a_id, b_id])
        ids.append(g["id"])
    especial = registrar(org, ruta, "Nafta 100%_literal", [(a_id, 2000)], [a_id, b_id], "2027-01-12", "TRANSPORTE")
    saldo_antes = b.get(ruta + "/saldos").body
    p1 = b.get(ruta + "/gastos/historial").body
    p2 = b.get(ruta + "/gastos/historial?desplazamiento=25").body
    assert (len(p1["items"]), len(p2["items"]), p1["total"], p1["limite"]) == (25, 3, 28, 25)
    assert len({g["id"] for g in p1["items"] + p2["items"]}) == 28
    assert p1["items"][0]["id"] == especial["id"]
    assert [g["id"] for g in p1["items"] + p2["items"]][1:] == ids[::-1]
    filtrada = b.get(ruta + "/gastos/historial?texto=naFTA&categoria=TRANSPORTE&desde=2027-01-12&hasta=2027-01-12").body
    assert filtrada["total"] == 1 and filtrada["items"][0]["id"] == especial["id"]
    assert b.get(ruta + "/gastos/historial?texto=%25_literal").body["total"] == 1
    assert b.get(ruta + "/gastos/historial?texto=Inexistente").body["items"] == []
    assert b.get(ruta + "/gastos/historial?desplazamiento=100").body["items"] == []
    assert b.get(ruta + "/saldos").body == saldo_antes
    assert saldo_antes["totalGastado"] == 29000
    assert next(s["saldo"] for s in saldo_antes["saldos"] if s["miembroId"] == b_id) == -14500
    for query in ("limite=101", "limite=0", "desplazamiento=-1", "vista=otro", "categoria=INVALIDA", "desde=no-fecha", "desde=2027-01-13&hasta=2027-01-10"):
        assert b.get(ruta + "/gastos/historial?" + query).status_code == 422, query
