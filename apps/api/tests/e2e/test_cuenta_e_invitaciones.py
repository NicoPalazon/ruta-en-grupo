from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from .conftest import CORREOS, Cliente, sql, viaje_con_grupo


def test_perfil_solo_modifica_el_nombre_de_su_cuenta_y_persiste():
    vid, org, (otro,), _, _ = viaje_con_grupo(["Perfil Org", "Perfil Otro"])
    original = org.usuario.copy()
    r = org.put("/auth/yo", {"nombre": "  Nombre actualizado  ", "email": otro.usuario["email"], "id": otro.usuario["id"]})
    assert r.status_code == 200, r.text
    assert r.body["usuario"] == {**original, "nombre": "Nombre actualizado"}
    assert "token" not in r.body  # el token solo viaja en la cookie httpOnly
    assert org.get("/auth/yo").body["nombre"] == "Nombre actualizado"
    assert otro.get("/auth/yo").body["nombre"] == "Perfil Otro"
    assert next(m for m in otro.get(f"/viajes/{vid}").body["miembros"] if m["usuarioId"] == original["id"])["nombre"] == "Nombre actualizado"
    assert org.put("/auth/yo", {"nombre": "   "}).status_code == 422
    assert Cliente().put("/auth/yo", {"nombre": "Anónimo"}).status_code == 401
    assert org.post("/auth/login", {"email": original["email"], "password": "password123"}).status_code == 200


def test_enlace_reutilizable_permisos_revocacion_y_reemplazo():
    vid, org, _, _, _ = viaje_con_grupo(["Enlace Org"])
    integrante = Cliente.registrar("Enlace Miembro")
    ruta = f"/viajes/{vid}/enlace-invitacion"
    assert org.get(ruta).body is None
    creada = org.post(ruta)
    assert creada.status_code == 201, creada.text
    token = creada.body["token"]
    assert integrante.post(f"/invitaciones/{token}/aceptar").status_code == 200
    for metodo in (integrante.get, integrante.post, integrante.delete):
        assert metodo(ruta).status_code == 403
    anonimo = Cliente()
    vista = anonimo.get(f"/invitaciones/{token}")
    assert vista.status_code == 200 and vista.body["tipo"] == "ENLACE"
    assert vista.body["email"] is None and vista.body["vigente"]
    assert anonimo.post(f"/invitaciones/{token}/aceptar").status_code == 401
    a, b = Cliente.registrar("Compartido A"), Cliente.registrar("Compartido B")
    for c in (a, b, a):
        assert c.post(f"/invitaciones/{token}/aceptar").status_code == 200
    assert len(org.get(f"/viajes/{vid}").body["miembros"]) == 4
    assert org.delete(ruta).status_code == 204
    assert not anonimo.get(f"/invitaciones/{token}").body["vigente"]
    nuevo = Cliente.registrar("Compartido C")
    assert nuevo.post(f"/invitaciones/{token}/aceptar").status_code == 409
    otro_token = org.post(ruta).body["token"]
    assert otro_token != token
    assert nuevo.post(f"/invitaciones/{token}/aceptar").status_code == 404
    assert nuevo.post(f"/invitaciones/{otro_token}/aceptar").status_code == 200


def test_enlace_vencido_o_viaje_finalizado_no_admite_integrantes():
    vid, org, _, _, _ = viaje_con_grupo(["Vencido Org"])
    ruta = f"/viajes/{vid}/enlace-invitacion"
    token = org.post(ruta).body["token"]
    c = Cliente.registrar("Vencido Invitado")
    sql("UPDATE nucleo.enlace_invitacion SET vence_en = now() - interval '1 minute' WHERE viaje_id = %s", (vid,))
    assert not c.get(f"/invitaciones/{token}").body["vigente"]
    assert c.post(f"/invitaciones/{token}/aceptar").status_code == 409
    token = org.post(ruta).body["token"]
    assert org.post(f"/viajes/{vid}/finalizar").status_code == 200
    assert not c.get(f"/invitaciones/{token}").body["vigente"]
    assert c.post(f"/invitaciones/{token}/aceptar").status_code == 409
    assert org.post(ruta).status_code == 409


def test_dos_altas_concurrentes_no_superan_el_ultimo_cupo():
    vid, org, _, _, _ = viaje_con_grupo(["Cupo Org"])
    token = org.post(f"/viajes/{vid}/enlace-invitacion").body["token"]
    for n in range(18):
        c = Cliente.registrar(f"Cupo Base {n}")
        assert c.post(f"/invitaciones/{token}/aceptar").status_code == 200
    candidatos = [Cliente.registrar("Ultimo A"), Cliente.registrar("Ultimo B")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        resultados = list(pool.map(lambda c: c.post(f"/invitaciones/{token}/aceptar").status_code, candidatos))
    assert sorted(resultados) == [200, 409]
    assert len(org.get(f"/viajes/{vid}").body["miembros"]) == 20


def test_sesion_en_cookie_httponly_y_cierre_de_sesion():
    c = Cliente()
    r = c.post("/auth/registro", {"nombre": "Cookie", "email": f"cookie.{id(c)}@test.com", "password": "password123"})
    assert r.status_code == 201, r.text
    assert set(r.body) == {"usuario"}  # el token no está al alcance del JavaScript
    cookie = r.headers["set-cookie"].lower()
    assert "sesion=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert c.get("/auth/yo").status_code == 200
    assert c.post("/auth/salir").status_code == 204
    r = c.get("/auth/yo")
    assert r.status_code == 401 and r.body["code"] == "IDENTIDAD_SIN_SESION"


def test_login_limita_intentos_y_respeta_espacios_en_la_contrasena():
    email = f"intentos.{id(object())}@test.com"
    c = Cliente()
    assert c.post("/auth/registro", {"nombre": "Intentos", "email": email, "password": "  clave con espacios  "}).status_code == 201
    # La contraseña se usa tal cual: sin los espacios no entra.
    assert Cliente().post("/auth/login", {"email": email, "password": "clave con espacios"}).status_code == 401
    for _ in range(4):
        assert Cliente().post("/auth/login", {"email": email, "password": "incorrecta"}).status_code == 401
    r = Cliente().post("/auth/login", {"email": email, "password": "  clave con espacios  "})
    assert r.status_code == 429 and r.body["code"] == "IDENTIDAD_DEMASIADOS_INTENTOS"
    # Una cuenta inexistente responde igual que una contraseña mala (no revela si existe).
    nadie = Cliente().post("/auth/login", {"email": f"nadie.{id(object())}@test.com", "password": "x"})
    assert nadie.status_code == 401 and nadie.body["code"] == "IDENTIDAD_CREDENCIALES_INVALIDAS"


def test_cuenta_nueva_se_une_por_enlace_sin_correo():
    vid, org, _, _, miembro_de = viaje_con_grupo(["Organizador"])
    nuevo = Cliente.registrar("Cuenta Nueva")
    assert nuevo.get("/auth/yo").status_code == 200
    assert not list(CORREOS.glob("*.json"))
    assert nuevo.post("/auth/verificar-email/reenviar").status_code == 404
    assert org.post(f"/viajes/{vid}/invitaciones", {"email": nuevo.usuario["email"]}).status_code == 404

    token_anterior = uuid4().hex
    sql(
        "INSERT INTO nucleo.invitacion (id, viaje_id, email, token, estado, fecha_envio, fecha_vencimiento, invitada_por_miembro_id) "
        "VALUES (%s, %s, %s, %s, 'PENDIENTE', now(), now() + interval '1 day', %s)",
        (str(uuid4()), vid, nuevo.usuario["email"], token_anterior, miembro_de(org)),
    )
    assert nuevo.get(f"/invitaciones/{token_anterior}").status_code == 404
    assert nuevo.post(f"/invitaciones/{token_anterior}/aceptar").status_code == 404

    enlace = org.post(f"/viajes/{vid}/enlace-invitacion")
    assert enlace.status_code == 201
    assert nuevo.post(f"/invitaciones/{enlace.body['token']}/aceptar").status_code == 200
    assert nuevo.get(f"/viajes/{vid}").status_code == 200
