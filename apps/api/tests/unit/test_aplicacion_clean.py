"""Casos de uso contra contratos en memoria, sin SQL ni adaptadores HTTP."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from viajes.modules.finanzas.application.puertos import GastoRepositorio
from viajes.modules.finanzas.application.servicio import FinanzasService
from viajes.modules.identidad.application.auth import AuthService
from viajes.modules.identidad.domain.usuario import Usuario
from viajes.modules.nucleo.public_api import MiembroContexto
from viajes.shared.application.puertos import PublicadorEventos, UnidadDeTrabajo
from viajes.shared.domain.errores import DomainError


class GastosEnMemoria(GastoRepositorio):
    def __init__(self, pasos):
        self.pasos, self.datos = pasos, {}

    async def guardar(self, gasto):
        self.pasos.append("guardar")
        self.datos[gasto.id] = gasto

    async def por_id(self, viaje_id, id):
        gasto = self.datos.get(id)
        return gasto if gasto and gasto.viaje_id == viaje_id else None

    async def de_viaje(self, viaje_id):
        return [g for g in self.datos.values() if g.viaje_id == viaje_id]


    async def pagina(self, *args, **kwargs):
        raise NotImplementedError("Este doble solo prueba escrituras de CU2")


class TransaccionDePrueba(UnidadDeTrabajo):
    def __init__(self, pasos, falla):
        self.pasos, self.falla = pasos, falla

    async def confirmar(self):
        self.pasos.append("confirmar")
        if self.falla:
            raise RuntimeError("falló el commit")


class AvisosDePrueba(PublicadorEventos):
    def __init__(self, pasos):
        self.pasos = pasos

    async def publicar(self, tipo, viaje_id, id=None):
        self.pasos.append(tipo)


def escenario(falla_commit=False):
    pasos = []
    gastos = GastosEnMemoria(pasos)
    miembros = SimpleNamespace(ids_de_miembros=AsyncMock(return_value={"ana", "beto"}),
                               info=AsyncMock(return_value={"monedaBase": "ARS"}))
    servicio = FinanzasService(gastos, None, miembros, None,
                              TransaccionDePrueba(pasos, falla_commit), AvisosDePrueba(pasos), None,
                              SimpleNamespace(validar=AsyncMock()))
    contexto = MiembroContexto("ana", "usuario-ana", "viaje", "ORGANIZADOR", True, False)
    datos = {"concepto": "Cena", "fecha": "2026-11-12", "monto_total": 10000, "moneda": "ARS",
             "categoria": "COMIDA", "aportes": [("ana", 6000), ("beto", 4000)],
             "participantes": ["ana", "beto"], "criterio": {"tipo": "IGUALITARIA", "params": {}}}
    return servicio, contexto, datos, gastos, pasos


@pytest.mark.asyncio
async def test_CU2_publica_solo_despues_de_confirmar_sin_adaptadores_reales():
    servicio, contexto, datos, gastos, pasos = escenario()
    salida = await servicio.registrar_gasto(contexto, datos)
    assert sum(p["monto"] for p in salida["partes"]) == 10000
    assert await gastos.por_id(contexto.viaje_id, salida["id"]) is not None
    assert pasos == ["guardar", "confirmar", "gasto.cambiado", "saldos.actualizados"]


@pytest.mark.asyncio
async def test_CU2_distribucion_invalida_no_guarda_ni_confirma_ni_publica():
    servicio, contexto, datos, gastos, pasos = escenario()
    datos["aportes"] = [("ana", 8000)]
    with pytest.raises(DomainError) as error:
        await servicio.registrar_gasto(contexto, datos)
    assert error.value.code == "FINANZAS_DISTRIBUCION_INVALIDA"
    assert not gastos.datos and pasos == []


@pytest.mark.asyncio
async def test_CU2_si_falla_commit_no_publica_un_exito():
    servicio, contexto, datos, _, pasos = escenario(falla_commit=True)
    with pytest.raises(RuntimeError, match="falló el commit"):
        await servicio.registrar_gasto(contexto, datos)
    assert pasos == ["guardar", "confirmar"]


@pytest.mark.asyncio
async def test_login_valida_credenciales_sin_conocer_el_transporte():
    usuario = Usuario("ana", "Ana", "ana@example.com", "hash-de-prueba")
    usuarios = SimpleNamespace(por_email=AsyncMock(return_value=usuario))
    hasher = SimpleNamespace(verificar=lambda plano, hash: plano == "password123" and hash == usuario.password_hash)
    servicio = AuthService(usuarios, hasher)
    assert await servicio.login("ana@example.com", "password123") == usuario


def test_todo_el_nucleo_se_importa_sin_dependencias_externas():
    raiz = Path(__file__).resolve().parents[2]
    archivos = [p for p in (raiz / "viajes").rglob("*.py")
                if "application" in p.parts or "domain" in p.parts or p.name == "public_api.py"]
    modulos = sorted({".".join(p.relative_to(raiz).with_suffix("").parts[:-1]
                              if p.name == "__init__.py" else p.relative_to(raiz).with_suffix("").parts)
                      for p in archivos})
    codigo = "import importlib; nombres=" + json.dumps(modulos) + "; [importlib.import_module(n) for n in nombres]"
    resultado = subprocess.run([sys.executable, "-S", "-c", codigo], cwd=raiz, capture_output=True, text=True, timeout=15)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
