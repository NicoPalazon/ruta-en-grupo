from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import Field, model_validator

from ....shared.interface.http import Entrada
from ...identidad.http_api import usuario_actual
from ...identidad.public_api import UsuarioAutenticado
from ..application.miembros import MiembroContexto
from ..application.puertos import CatalogoLugaresMapa
from ..application.viajes import ViajesService
from .deps import lugares_mapa, miembro_actual, organizador_actual, viajes_service
from .esquemas import (
    EnlaceSalida,
    IngresoSalida,
    LugarMapaSalida,
    UbicacionCompartidaSalida,
    ViajeDetalleSalida,
    ViajeResumenSalida,
    ViajeSalida,
    VistaInvitacionSalida,
)

router = APIRouter(tags=["núcleo"])


@router.get("/viajes/{viajeId}/enlace-invitacion", response_model=EnlaceSalida | None, summary="Enlace general del viaje (organizador)")
async def enlace_invitacion(m: MiembroContexto = Depends(organizador_actual), s: ViajesService = Depends(viajes_service)):
    return await s.enlace_de_viaje(m)


@router.post("/viajes/{viajeId}/enlace-invitacion", status_code=201, response_model=EnlaceSalida, summary="Generar o reemplazar enlace general")
async def crear_enlace(m: MiembroContexto = Depends(organizador_actual), s: ViajesService = Depends(viajes_service)):
    return await s.crear_enlace(m)


@router.delete("/viajes/{viajeId}/enlace-invitacion", status_code=204, summary="Revocar enlace general")
async def revocar_enlace(m: MiembroContexto = Depends(organizador_actual), s: ViajesService = Depends(viajes_service)):
    await s.revocar_enlace(m)


@router.get("/lugares-mapa", response_model=list[LugarMapaSalida], summary="Buscar ciudades para iniciar el mapa")
async def buscar_lugares_mapa(q: str = Query(min_length=2, max_length=80),
                            _: UsuarioAutenticado = Depends(usuario_actual),
                            catalogo: CatalogoLugaresMapa = Depends(lugares_mapa)):
    return await catalogo.buscar(q)


class CrearViaje(Entrada):
    nombre: str = Field(min_length=1, max_length=120)
    descripcion: str | None = Field(default=None, max_length=2000)
    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    moneda_base: str = Field(default="ARS", pattern=r"^[A-Z]{3}$")
    zona_horaria: str = Field(default="America/Argentina/Buenos_Aires", max_length=60)
    lugar_inicial_mapa_id: int | None = Field(default=None, gt=0, le=2147483647)

    @model_validator(mode="after")
    def _periodo(self):
        if self.fecha_inicio and self.fecha_fin and self.fecha_fin < self.fecha_inicio:
            raise ValueError("fechaFin debe ser posterior o igual a fechaInicio")
        return self


class Periodo(Entrada):
    fecha_inicio: date
    fecha_fin: date


class Activar(Entrada):
    activar: bool


iso = lambda d: d.isoformat() if d else None  # noqa: E731


@router.post("/viajes", status_code=201, response_model=ViajeDetalleSalida, summary="Crear un viaje")
async def crear(b: CrearViaje, u: UsuarioAutenticado = Depends(usuario_actual), s: ViajesService = Depends(viajes_service)):
    return await s.crear(u, nombre=b.nombre, descripcion=b.descripcion, fecha_inicio=iso(b.fecha_inicio),
                         fecha_fin=iso(b.fecha_fin), moneda_base=b.moneda_base, zona_horaria=b.zona_horaria,
                         lugar_inicial_mapa_id=b.lugar_inicial_mapa_id)


@router.get("/viajes", response_model=list[ViajeResumenSalida], summary="Mis viajes")
async def mis_viajes(u: UsuarioAutenticado = Depends(usuario_actual), s: ViajesService = Depends(viajes_service)):
    return await s.mis_viajes(u.id)


@router.get("/viajes/{viajeId}", response_model=ViajeDetalleSalida, summary="Detalle del viaje")
async def detalle(m: MiembroContexto = Depends(miembro_actual), s: ViajesService = Depends(viajes_service)):
    return await s.detalle(m.viaje_id, m.usuario_id)


@router.post("/viajes/{viajeId}/decisiones/{id}/aplicar-fechas", response_model=ViajeSalida)
async def aplicar_fechas(id: str, m: MiembroContexto = Depends(organizador_actual), s: ViajesService = Depends(viajes_service)):
    return await s.aplicar_fechas(m, id)


@router.put("/viajes/{viajeId}/periodo", response_model=ViajeSalida, summary="Definir el período del viaje")
async def periodo(b: Periodo, m: MiembroContexto = Depends(organizador_actual), s: ViajesService = Depends(viajes_service)):
    return await s.definir_periodo(m, b.fecha_inicio.isoformat(), b.fecha_fin.isoformat())


@router.post("/viajes/{viajeId}/finalizar", response_model=ViajeSalida, summary="Archivar el viaje")
async def finalizar(m: MiembroContexto = Depends(organizador_actual), s: ViajesService = Depends(viajes_service)):
    return await s.finalizar(m)


@router.post("/viajes/{viajeId}/abandonar", status_code=204)
async def abandonar(m: MiembroContexto = Depends(miembro_actual), s: ViajesService = Depends(viajes_service)):
    await s.abandonar(m)
    return Response(status_code=204)


@router.delete("/viajes/{viajeId}/miembros/{miembroId}", status_code=204, summary="Retirar a un integrante")
async def expulsar(miembroId: str, m: MiembroContexto = Depends(organizador_actual),
                   s: ViajesService = Depends(viajes_service)):
    await s.expulsar(m, miembroId)
    return Response(status_code=204)


@router.post("/viajes/{viajeId}/miembros/{miembroId}/transferir-organizacion", status_code=204)
@router.post("/viajes/{viajeId}/miembros/{miembroId}/promover", status_code=204, deprecated=True)
async def promover(miembroId: str, m: MiembroContexto = Depends(organizador_actual), s: ViajesService = Depends(viajes_service)):
    await s.promover(m, miembroId)
    return Response(status_code=204)


@router.put("/viajes/{viajeId}/yo/ubicacion", response_model=UbicacionCompartidaSalida, summary="Activar o desactivar compartir ubicación (CU3)")
async def ubicacion(b: Activar, m: MiembroContexto = Depends(miembro_actual), s: ViajesService = Depends(viajes_service)):
    return await s.cambiar_ubicacion(m, b.activar)


@router.get("/invitaciones", include_in_schema=False)
async def bandeja_retirada(_: UsuarioAutenticado = Depends(usuario_actual)) -> list:
    # Compatibilidad con una versión anterior de la portada durante el despliegue.
    return []


@router.get("/invitaciones/{token}", response_model=VistaInvitacionSalida, summary="Vista pública de una invitación (sin sesión)")
async def ver_invitacion(token: str, s: ViajesService = Depends(viajes_service)):
    return await s.ver_invitacion(token)


@router.post("/invitaciones/{token}/aceptar", response_model=IngresoSalida, summary="Unirse por enlace")
async def aceptar(token: str, u: UsuarioAutenticado = Depends(usuario_actual), s: ViajesService = Depends(viajes_service)):
    return await s.unirse_por_enlace(token, u)
