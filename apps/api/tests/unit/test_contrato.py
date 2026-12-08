"""API-05 · Regla del ADR 0018 como test: toda respuesta con cuerpo declara su esquema (`response_model`).

Si alguien agrega una ruta que devuelve un dict sin modelo, el OpenAPI queda con un esquema vacío,
el front no puede generar su tipo y este test falla. `/health/*` queda afuera: es para la infraestructura.
"""

from fastapi import FastAPI

from viajes.main import app


def operaciones_sin_esquema(openapi: dict) -> list[str]:
    faltan = []
    for ruta, operaciones in openapi["paths"].items():
        if not ruta.startswith("/api/v1"):
            continue
        for metodo, op in operaciones.items():
            for codigo, respuesta in op["responses"].items():
                if not codigo.startswith("2") or codigo == "204":
                    continue
                esquema = respuesta.get("content", {}).get("application/json", {}).get("schema")
                if not esquema:
                    faltan.append(f"{metodo.upper()} {ruta} ({codigo})")
    return faltan


def test_toda_ruta_de_la_api_declara_su_respuesta():
    assert operaciones_sin_esquema(app.openapi()) == []


def test_el_control_detecta_una_ruta_sin_response_model():
    prueba = FastAPI()

    @prueba.get("/api/v1/sin-contrato")
    async def sin_contrato():
        return {"x": 1}

    assert operaciones_sin_esquema(prueba.openapi()) == ["GET /api/v1/sin-contrato (200)"]
