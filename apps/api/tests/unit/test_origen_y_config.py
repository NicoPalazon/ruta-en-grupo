"""API-10 (política de origen) y REP-06 (configuración de producción), sin base de datos."""

import pytest

from viajes.shared.infrastructure.config import leer_config
from viajes.shared.interface.origen import origen_permitido

WEB = ["http://localhost:3000"]


def test_origen_permitido():
    assert origen_permitido(None, "api:8000", WEB)  # no es un navegador
    assert origen_permitido("http://localhost:3000", "api:8000", WEB)  # la web, vía rewrite
    assert origen_permitido("http://localhost:8000", "localhost:8000", WEB)  # /api/docs de la propia API
    assert not origen_permitido("https://malicioso.example", "localhost:8000", WEB)
    assert not origen_permitido("http://localhost:3000.malicioso.example", "localhost:8000", WEB)


def test_produccion_exige_un_secreto_externo_y_largo():
    prod = {"ENTORNO": "produccion"}
    with pytest.raises(RuntimeError, match="obligatorio"):
        leer_config(prod)
    with pytest.raises(RuntimeError, match="32 bytes"):
        leer_config({**prod, "JWT_SECRET": "corto"})
    with pytest.raises(RuntimeError, match="repositorio"):
        leer_config({**prod, "JWT_SECRET": "solo-desarrollo-local-arqweb-no-produccion"})
    cfg = leer_config({**prod, "JWT_SECRET": "x" * 40})
    assert cfg.cookie_segura


def test_desarrollo_arranca_sin_configurar_nada():
    cfg = leer_config({})
    assert cfg.jwt_secret and not cfg.cookie_segura and cfg.url_web == "http://localhost:3000"
