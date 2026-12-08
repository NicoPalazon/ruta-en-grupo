from .conftest import Cliente


def test_busca_ciudades_de_distintos_paises_por_palabras_y_prefijos():
    ruta = "/lugares-mapa?q=barilo"
    assert Cliente().get(ruta).status_code == 401
    c = Cliente.registrar("Búsqueda de lugares")

    bariloche = c.get(ruta)
    assert bariloche.status_code == 200
    assert bariloche.body[0] == {
        "id": 7647007, "nombre": "San Carlos de Bariloche", "pais": "AR",
        "region": "Rio Negro", "latitud": -41.14557, "longitud": -71.30822,
    }
    assert c.get("/lugares-mapa?q=san+carlos+barilo").body[0]["id"] == 7647007
    assert any(r["pais"] == "JP" for r in c.get("/lugares-mapa?q=kyoto").body)
    cordoba = c.get("/lugares-mapa?q=C%C3%B3rdoba").body
    assert cordoba == c.get("/lugares-mapa?q=cordoba").body
    assert {"AR", "ES"} <= {r["pais"] for r in cordoba}
    assert len(c.get("/lugares-mapa?q=sa").body) == 8
    assert c.get("/lugares-mapa?q=%21%21%26").body == []


def test_guarda_el_lugar_para_todo_el_grupo_y_admite_viajes_sin_eleccion():
    organizador = Cliente.registrar("Lugar organizador")
    sin_lugar = organizador.post("/viajes", {"nombre": "Sin elección"})
    assert sin_lugar.status_code == 201 and sin_lugar.body["lugarInicialMapa"] is None

    invalido = organizador.post("/viajes", {"nombre": "ID inválido", "lugarInicialMapaId": 2147483647})
    assert invalido.status_code == 422 and invalido.body["code"] == "NUCLEO_LUGAR_MAPA_INVALIDO"

    creado = organizador.post("/viajes", {"nombre": "Con mapa", "lugarInicialMapaId": 7647007})
    assert creado.status_code == 201
    id_viaje = creado.body["id"]
    elegido = creado.body["lugarInicialMapa"]
    assert elegido["id"] == 7647007
    assert elegido["longitud"] == -71.30822
    assert organizador.put(f"/viajes/{id_viaje}/periodo",
                           {"fechaInicio": "2027-03-01", "fechaFin": "2027-03-10"}).status_code == 200

    invitada = Cliente.registrar("Lugar integrante")
    enlace = organizador.post(f"/viajes/{id_viaje}/enlace-invitacion").body["token"]
    assert invitada.post(f"/invitaciones/{enlace}/aceptar").status_code == 200
    assert invitada.get(f"/viajes/{id_viaje}").body["lugarInicialMapa"] == elegido
