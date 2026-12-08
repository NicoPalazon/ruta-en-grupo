"""API-07 (WebSocket con sesión vencida o sin membresía) y API-10 (Origin) contra la API real."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from websockets.exceptions import ConnectionClosed, InvalidStatus

from .conftest import Cliente, SocketPrueba, sql, viaje_con_grupo


def _cerrado_con(socket: SocketPrueba, codigo: int, timeout: float = 5) -> bool:
    fin = time.monotonic() + timeout
    try:
        while time.monotonic() < fin:
            socket.ws.recv(timeout=fin - time.monotonic())
    except ConnectionClosed as e:
        return e.rcvd is not None and e.rcvd.code == codigo
    except TimeoutError:
        return False
    return False


def test_escrituras_desde_otro_origen_se_rechazan():
    vid, org, _, _, _ = viaje_con_grupo(["Origen Org", "Origen B"])
    propuesta = {"tipo": "DESTINO", "titulo": "Cerro"}
    r = org.post(f"/viajes/{vid}/propuestas", propuesta, {"origin": "https://malicioso.example"})
    assert r.status_code == 403 and r.body["code"] == "ORIGEN_NO_PERMITIDO"
    assert org.post(f"/viajes/{vid}/propuestas", propuesta, {"origin": "http://localhost:3000"}).status_code == 201
    assert org.post(f"/viajes/{vid}/propuestas", propuesta).status_code == 201  # sin Origin: no es un navegador
    assert org.get(f"/viajes/{vid}/propuestas").status_code == 200  # las lecturas no se controlan


def test_websocket_rechaza_otro_origen():
    _, org, _, _, _ = viaje_con_grupo(["WS Origen Org"])
    with pytest.raises((InvalidStatus, ConnectionClosed, OSError)):
        malo = SocketPrueba(org.token, origen="https://malicioso.example")
        malo.ws.recv(timeout=2)
    bueno = SocketPrueba(org.token, origen="http://localhost:3000")
    bueno.cerrar()


def test_socket_con_sesion_vencida_se_cierra_sin_trafico():
    vid, _, (ma,), _, _ = viaje_con_grupo(["WS Vence Org", "WS Vence Ma"])
    sql("UPDATE identidad.sesion_web SET vence_inactividad_en=now()+interval '2 seconds' WHERE usuario_id=%s",
        (ma.usuario["id"],))
    s = SocketPrueba(ma.token)
    s.suscribir(vid)
    assert _cerrado_con(s, 4401)
    assert ma.get("/auth/yo").status_code == 401


def test_sesion_unica_cancelar_confirmar_y_reactivar_dispositivo_recordado():
    vid, org, _, _, _ = viaje_con_grupo(["Sesión única"])
    credenciales = {"email": org.usuario["email"], "password": "password123", "recordar": True}
    assert org.post("/auth/login", credenciales).status_code == 200
    recordatorio = org.http.cookies["recordar"]
    a = SocketPrueba(org.token)
    a.suscribir(vid)
    b = Cliente()
    intento = b.post("/auth/login", credenciales)
    assert intento.status_code == 409 and intento.body["code"] == "SESSION_ACTIVE_ELSEWHERE"
    assert "activar=" in intento.headers["set-cookie"] and "samesite=strict" in intento.headers["set-cookie"].lower()
    assert b.get("/auth/yo").status_code == 401 and org.get("/auth/yo").status_code == 200
    assert b.post("/auth/cancelar-cambio").status_code == 204
    assert b.post("/auth/confirmar-cambio").status_code == 401
    assert b.post("/auth/login", credenciales).status_code == 409
    assert b.post("/auth/confirmar-cambio", h={"Origin": "https://externo.test"}).status_code == 403
    assert b.post("/auth/confirmar-cambio").status_code == 200
    assert _cerrado_con(a, 4409)
    assert org.get("/auth/yo").body["code"] == "SESSION_REPLACED"
    assert org.get("/auth/estado").body == {"sesion": "reemplazada", "dispositivoRecordado": True}

    assert org.post("/auth/activar").status_code == 409
    assert org.get("/auth/yo").status_code == 401
    reemplazo = org.post("/auth/confirmar-cambio")
    assert reemplazo.status_code == 200
    assert org.http.cookies["recordar"] != recordatorio
    assert b.get("/auth/yo").body["code"] == "SESSION_REPLACED"

    prestada = Cliente()
    prestada.http.cookies.set("sesion", org.http.cookies["sesion"])
    assert org.post("/auth/salir", {"olvidar": True}).status_code == 204
    assert prestada.get("/auth/yo").status_code == 401
    assert org.post("/auth/activar").status_code == 401


def test_dos_confirmaciones_compiten_por_la_misma_sesion():
    _, a, _, _, _ = viaje_con_grupo(["Confirmación concurrente"])
    b, c = Cliente(), Cliente()
    login = {"email": a.usuario["email"], "password": "password123"}
    for cliente in (b, c):
        assert cliente.post("/auth/login", login).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        codigos = list(ejecutor.map(lambda cliente: cliente.post("/auth/confirmar-cambio").status_code, (b, c)))
    assert sorted(codigos) == [200, 409]
    assert sorted(cliente.get("/auth/yo").status_code for cliente in (a, b, c)) == [200, 401, 401]
