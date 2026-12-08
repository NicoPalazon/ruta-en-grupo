"""Levanta la API real (uvicorn, proceso aparte) contra Postgres y el transporte configurado, con una base limpia."""

from __future__ import annotations

import itertools
import json
import os
import random
import string
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

import httpx
import psycopg2
import pytest
from websockets.sync.client import connect

PUERTO = 8100
BASE = f"http://localhost:{PUERTO}"
TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/viajes_test")
RAIZ = Path(__file__).resolve().parents[2]
# Una regresión comprueba que el alta no deja mensajes de confirmación.
CORREOS = Path(tempfile.mkdtemp(prefix="correos-e2e-"))


def sql(query: str, params: tuple = ()) -> None:
    with psycopg2.connect(TEST_DB) as c, c.cursor() as cur:
        cur.execute(query, params)


@pytest.fixture(scope="session", autouse=True)
def api():
    sql("DROP SCHEMA IF EXISTS plataforma, identidad, nucleo, decisiones, planificacion, finanzas, tiempo_real CASCADE")
    env = {**os.environ, "DATABASE_URL": TEST_DB,
           "JWT_SECRET": "secreto-de-test-con-mas-de-32-bytes!!", "CORREO_DIR": str(CORREOS)}
    # PIPE sin un lector se llena en suites largas y bloquea el event loop al loguear.
    # El archivo temporal conserva el diagnóstico de arranque sin frenar a uvicorn.
    with tempfile.TemporaryFile() as logs:
        p = subprocess.Popen([sys.executable, "-m", "uvicorn", "viajes.main:app", "--port", str(PUERTO)],
                             cwd=RAIZ, env=env, stdout=logs, stderr=subprocess.STDOUT)
        try:
            for _ in range(80):
                try:
                    if httpx.get(f"{BASE}/health/ready").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            else:
                p.kill()
                p.wait()
                logs.seek(0)
                raise RuntimeError(logs.read().decode())
            yield
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()


class Cliente:
    def __init__(self) -> None:
        self.token = ""
        self.usuario: dict = {}
        self.http = httpx.Client(base_url=f"{BASE}/api/v1", timeout=10)

    def req(self, metodo: str, ruta: str, body=None, headers: dict | None = None):
        # La sesión viaja en la cookie httpOnly que guarda el cliente httpx (como un navegador).
        r = self.http.request(metodo, ruta, json=body, headers=headers or {})
        r.body = r.json() if r.content else None  # type: ignore[attr-defined]
        return r

    def get(self, r):
        return self.req("GET", r)

    def post(self, r, b=None, h=None):
        return self.req("POST", r, b if b is not None else {}, h)

    def put(self, r, b=None):
        return self.req("PUT", r, b if b is not None else {})

    def patch(self, r, b=None):
        return self.req("PATCH", r, b if b is not None else {})

    def delete(self, r):
        return self.req("DELETE", r)

    def reingresar(self) -> None:
        # Un downgrade a 0017 o anterior elimina las nuevas sesiones web.
        r = self.post("/auth/login", {"email": self.usuario["email"], "password": "password123"})
        assert r.status_code == 200, r.text
        self.token = self.http.cookies["sesion"]

    @staticmethod
    def registrar(nombre: str) -> Cliente:
        c = Cliente()
        base = "".join(ch for ch in unicodedata.normalize("NFD", nombre) if ch.isalnum()).lower()
        email = f"{base}.{time.time_ns()}{''.join(random.choices(string.ascii_lowercase, k=4))}@test.com"
        r = c.post("/auth/registro", {"nombre": nombre, "email": email, "password": "password123"})
        assert r.status_code == 201, r.text
        c.usuario = r.body["usuario"]
        c.token = c.http.cookies["sesion"]  # solo para abrir el WebSocket de prueba
        return c


def viaje_con_grupo(nombres: list[str], **extra):
    """Viaje con organizador + integrantes que aceptaron la invitación."""
    org, *resto = [Cliente.registrar(n) for n in nombres]
    v = org.post("/viajes", {"nombre": "Bariloche 2027", "monedaBase": "ARS", "fechaInicio": "2027-01-10", "fechaFin": "2027-01-15", **extra})
    assert v.status_code == 201, v.text
    vid = v.body["id"]
    if resto:
        inv = org.post(f"/viajes/{vid}/enlace-invitacion")
        assert inv.status_code == 201
    for c in resto:
        assert c.post(f"/invitaciones/{inv.body['token']}/aceptar").status_code == 200
    det = org.get(f"/viajes/{vid}").body

    def miembro_de(c: Cliente) -> str:
        return next(m["id"] for m in det["miembros"] if m["usuarioId"] == c.usuario["id"])

    return vid, org, resto, [org, *resto], miembro_de


class SocketPrueba:
    """Cliente WebSocket sincrónico con acks por `ref` y espera de eventos."""

    _refs = itertools.count(1)

    def __init__(self, token: str, origen: str | None = "http://localhost:3000"):
        cabeceras = {"Cookie": f"sesion={token}", **({"Origin": origen} if origen else {})}
        self.ws = connect(f"ws://localhost:{PUERTO}/api/v1/ws", open_timeout=5, additional_headers=cabeceras)
        self.buffer: list[dict] = []

    def _recibir(self, timeout: float) -> dict:
        return json.loads(self.ws.recv(timeout=timeout))

    def enviar(self, tipo: str, **datos) -> int:
        ref = next(self._refs)
        self.ws.send(json.dumps({"tipo": tipo, "ref": ref, **datos}))
        return ref

    def suscribir(self, viaje_id: str):
        ref = self.enviar("posiciones:suscribir", viajeId=viaje_id)
        return self.esperar("posiciones:snapshot", lambda m: m["ref"] == ref)

    def emitir(self, tipo: str, **datos) -> dict:
        ref = self.enviar(tipo, **datos)
        fin = time.monotonic() + 5
        while time.monotonic() < fin:
            m = self._recibir(fin - time.monotonic())
            if m.get("tipo") == "ack" and m.get("ref") == ref:
                return m
            self.buffer.append(m)
        raise TimeoutError(f"sin ack para {tipo}")

    def esperar(self, tipo: str, filtro=lambda m: True, timeout: float = 5) -> dict:
        for i, m in enumerate(self.buffer):
            if m.get("tipo") == tipo and filtro(m):
                return self.buffer.pop(i)
        fin = time.monotonic() + timeout
        while time.monotonic() < fin:
            m = self._recibir(fin - time.monotonic())
            if m.get("tipo") == tipo and filtro(m):
                return m
            self.buffer.append(m)
        raise TimeoutError(f"timeout esperando {tipo}")

    def cerrar(self) -> None:
        self.ws.close()
