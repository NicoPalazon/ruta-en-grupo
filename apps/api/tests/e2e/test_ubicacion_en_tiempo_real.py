"""CU3 contra PostgreSQL y FastAPI reales. Los bloqueos solo afectan la base de prueba."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import psycopg2
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from .conftest import PUERTO, TEST_DB, Cliente, SocketPrueba, viaje_con_grupo


def reportar(socket, viaje, **datos):
    return socket.emitir("posicion:reportar", viajeId=viaje, **{
        "lat": -41.13, "lon": -71.31, "precisionMetros": 12,
        "capturadaEn": datetime.now(UTC).isoformat(),
        **datos,
    })


def esperar_persistencia(viaje, lat):
    limite = time.monotonic() + 4
    while time.monotonic() < limite:
        with psycopg2.connect(TEST_DB) as conexion, conexion.cursor() as cursor:
            cursor.execute("SELECT latitud FROM tiempo_real.ultima_ubicacion WHERE viaje_id=%s", (viaje,))
            if (lat,) in cursor.fetchall():
                return
        time.sleep(0.05)
    pytest.fail("La última posición no se persistió")


def test_publicar_sin_suscripcion_y_mirar_sin_consentimiento():
    viaje, org, (ma,), _, miembro_de = viaje_con_grupo(["Lu", "Ma"])
    intruso = Cliente.registrar("Ajeno")
    emisor, mapa, ajeno = SocketPrueba(org.token), SocketPrueba(ma.token), SocketPrueba(intruso.token)
    try:
        assert ajeno.emitir("posiciones:suscribir", viajeId=viaje)["code"] == "TIEMPO_REAL_VIAJE_NO_AUTORIZADO"
        assert mapa.suscribir(viaje)["posiciones"] == []
        assert reportar(emisor, viaje)["code"] == "TIEMPO_REAL_UBICACION_DESACTIVADA"
        assert org.put(f"/viajes/{viaje}/yo/ubicacion", {"activar": True}).status_code == 200
        assert org.get("/viajes").body[0]["compartiendoUbicacion"]
        assert reportar(emisor, viaje, lat=400)["estado"] == "rechazado"
        assert reportar(emisor, viaje, usuarioId=intruso.usuario["id"])["estado"] == "rechazado"
        ack = reportar(emisor, viaje)
        assert ack["estado"] == "aceptado" and "version" in ack
        assert reportar(emisor, viaje)["estado"] == "ignorado"
        posicion = mapa.esperar("posicion:actualizada")
        assert (posicion["miembroId"], posicion["lat"], posicion["version"]) == (miembro_de(org), -41.13, ack["version"])
        with pytest.raises(TimeoutError):
            emisor.esperar("posicion:actualizada", timeout=0.2)
        esperar_persistencia(viaje, -41.13)
        emisor.cerrar()
        assert org.post("/auth/salir").status_code == 204
        assert mapa.suscribir(viaje)["posiciones"][0]["miembroId"] == miembro_de(org)
        assert org.post("/auth/login", {"email": org.usuario["email"], "password": "password123"}).status_code == 200
        assert org.put(f"/viajes/{viaje}/yo/ubicacion", {"activar": False}).status_code == 200
        assert mapa.esperar("posicion:eliminada")["miembroId"] == miembro_de(org)
        assert mapa.suscribir(viaje)["posiciones"] == []
        assert org.post(f"/viajes/{viaje}/propuestas", {"tipo": "DESTINO", "titulo": "Lago"}).status_code == 201
        with pytest.raises(TimeoutError):
            mapa.esperar("viaje:evento", timeout=0.2)
    finally:
        for socket in (emisor, mapa, ajeno):
            socket.cerrar()
    for token, origen in (("", "http://localhost:3000"), (org.token, None)):
        with pytest.raises(InvalidStatus):
            SocketPrueba(token, origen)


def test_db_lenta_publica_antes_del_commit_y_snapshot_no_mezcla_memoria():
    viaje, org, (ma,), _, miembro_de = viaje_con_grupo(["GPS Org", "GPS Mapa"])
    org.put(f"/viajes/{viaje}/yo/ubicacion", {"activar": True})
    emisor, mapa, nuevo = SocketPrueba(org.token), SocketPrueba(ma.token), SocketPrueba(ma.token)
    try:
        assert mapa.suscribir(viaje)["posiciones"] == []
        with psycopg2.connect(TEST_DB) as bloqueo, bloqueo.cursor() as cursor:
            cursor.execute("LOCK TABLE tiempo_real.ultima_ubicacion IN SHARE MODE")
            assert reportar(emisor, viaje)["estado"] == "aceptado"
            assert mapa.esperar("posicion:actualizada")["miembroId"] == miembro_de(org)
            assert nuevo.suscribir(viaje)["posiciones"] == []
        esperar_persistencia(viaje, -41.13)
        with pytest.raises(TimeoutError):
            nuevo.esperar("posicion:actualizada", timeout=0.3)
        assert nuevo.suscribir(viaje)["posiciones"][0]["lat"] == -41.13

        time.sleep(2.05)
        assert reportar(emisor, viaje, capturadaEn=(datetime.now(UTC) - timedelta(seconds=20)).isoformat())["estado"] == "ignorado"
        with psycopg2.connect(TEST_DB) as bloqueo, bloqueo.cursor() as cursor:
            cursor.execute("LOCK TABLE tiempo_real.ultima_ubicacion IN ACCESS EXCLUSIVE MODE")
            ref = nuevo.enviar("posiciones:suscribir", viajeId=viaje)
            # Esperar a que el SELECT de la suscripción esté bloqueado.
            with psycopg2.connect(TEST_DB) as control, control.cursor() as actividad:
                limite = time.monotonic() + 3
                while True:
                    actividad.execute("SELECT EXISTS (SELECT 1 FROM pg_stat_activity "
                                      "WHERE wait_event_type='Lock' AND query LIKE 'SELECT tiempo_real.ultima_ubicacion%')")
                    if actividad.fetchone()[0]:
                        break
                    assert time.monotonic() < limite, "El snapshot no llegó al SELECT"
                    control.rollback()
                    time.sleep(0.03)
            assert reportar(emisor, viaje, lat=-42.1)["estado"] == "aceptado"
            assert mapa.esperar("posicion:actualizada")["lat"] == -42.1
        snapshot = nuevo.ws.recv(timeout=4)
        assert json.loads(snapshot)["ref"] == ref
        assert nuevo.esperar("posicion:actualizada")["lat"] == -42.1
        esperar_persistencia(viaje, -42.1)
    finally:
        for socket in (emisor, mapa, nuevo):
            socket.cerrar()


@pytest.mark.parametrize("accion", ["desactivar", "abandonar", "expulsar", "archivar"])
def test_revocacion_borra_y_no_resucita_con_un_upsert_pendiente(accion):
    viaje, org, (ma,), _, miembro_de = viaje_con_grupo(["Revocación Org", "Revocación Ma"])
    ruta = f"/viajes/{viaje}"
    ma.put(ruta + "/yo/ubicacion", {"activar": True})
    emisor, mapa = SocketPrueba(ma.token), SocketPrueba(org.token)
    try:
        mapa.suscribir(viaje)
        emisor.suscribir(viaje)
        bajas = {
            "desactivar": lambda: ma.put(ruta + "/yo/ubicacion", {"activar": False}),
            "abandonar": lambda: ma.post(ruta + "/abandonar"),
            "expulsar": lambda: org.delete(ruta + f"/miembros/{miembro_de(ma)}"),
            "archivar": lambda: org.post(ruta + "/finalizar"),
        }
        with ThreadPoolExecutor(max_workers=1) as ejecutor:
            with psycopg2.connect(TEST_DB) as bloqueo, bloqueo.cursor() as cursor:
                cursor.execute("LOCK TABLE tiempo_real.ultima_ubicacion IN SHARE MODE")
                assert reportar(emisor, viaje)["estado"] == "aceptado"
                mapa.esperar("posicion:actualizada")
                baja = ejecutor.submit(bajas[accion])
            assert baja.result(timeout=5).status_code in (200, 204)
        if accion == "archivar":
            mapa.esperar("posiciones:retiradas")
        else:
            assert mapa.esperar("posicion:eliminada")["miembroId"] == miembro_de(ma)
            assert mapa.suscribir(viaje)["posiciones"] == []
        assert reportar(emisor, viaje)["estado"] == "rechazado"
        if accion == "desactivar":
            assert ma.put(ruta + "/yo/ubicacion", {"activar": True}).status_code == 200
            assert mapa.suscribir(viaje)["posiciones"] == []
        if accion in ("archivar", "expulsar", "abandonar"):
            emisor.esperar("posiciones:retiradas")
            assert emisor.emitir("posiciones:suscribir", viajeId=viaje)["estado"] == "rechazado"
        with psycopg2.connect(TEST_DB) as conexion, conexion.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM tiempo_real.ultima_ubicacion WHERE viaje_id=%s", (viaje,))
            assert cursor.fetchone() == (0,)
    finally:
        emisor.cerrar()
        mapa.cerrar()

def test_permiso_websocket_usa_la_sesion_una_vez_y_respeta_su_revocacion():
    origen = "http://localhost:3000"
    url = f"ws://localhost:{PUERTO}/api/v1/ws"
    ruta = "/ws/permiso"
    cabeceras = {"Origin": origen}
    assert Cliente().post(ruta, h=cabeceras).status_code == 401
    usuario = Cliente.registrar("Permiso Mapa")
    emitido = usuario.post(ruta, h=cabeceras)
    assert emitido.status_code == 200 and emitido.headers["cache-control"] == "no-store"
    protocolos = ["ruta.ubicacion.v1", emitido.body["permiso"]]
    with connect(url, origin=origen, subprotocols=protocolos, open_timeout=5) as ws:
        assert ws.subprotocol == "ruta.ubicacion.v1"
    with pytest.raises(InvalidStatus):
        connect(url, origin=origen, subprotocols=protocolos, open_timeout=5)
    protocolos[1] = usuario.post(ruta, h=cabeceras).body["permiso"]
    assert usuario.post("/auth/salir").status_code == 204
    with pytest.raises(InvalidStatus):
        connect(url, origin=origen, subprotocols=protocolos, open_timeout=5)
