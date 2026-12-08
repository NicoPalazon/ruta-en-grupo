"""API-08 (intentos y contraseñas), sin base de datos."""

import pytest
from pydantic import ValidationError

from viajes.modules.identidad.infrastructure.adaptadores import IntentosEnMemoria
from viajes.modules.identidad.interface.rutas import Login, Registro


def test_intentos_bloquean_tras_cinco_fallos_y_se_liberan():
    t = [0.0]
    intentos = IntentosEnMemoria(maximo=5, ventana_s=900, reloj=lambda: t[0])
    for _ in range(4):
        intentos.fallo("a@t.com")
    assert intentos.segundos_de_bloqueo("a@t.com") == 0
    intentos.fallo("a@t.com")
    assert 0 < intentos.segundos_de_bloqueo("a@t.com") <= 900
    assert intentos.segundos_de_bloqueo("otro@t.com") == 0  # el bloqueo es por cuenta
    t[0] = 901
    assert intentos.segundos_de_bloqueo("a@t.com") == 0  # la ventana pasó
    intentos.fallo("a@t.com")
    intentos.exito("a@t.com")
    assert intentos.fallos.get("a@t.com") is None


def test_contrasenas_sin_recorte_y_maximo_72_bytes_al_registrar():
    base = {"nombre": "Ana", "email": "ana@test.com"}
    assert Registro(**base, password="  con espacios  ").password == "  con espacios  "
    assert Login(email="ana@test.com", password=" x ").password == " x "
    assert Registro(**base, password="ñ" * 36).password  # 72 bytes: entra justo
    with pytest.raises(ValidationError, match="72 bytes"):
        Registro(**base, password="ñ" * 37)  # 74 bytes
    with pytest.raises(ValidationError):
        Registro(**base, password="corta")
