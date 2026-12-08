"""Consulta PÚBLICA de Núcleo: es la única forma en que los otros módulos conocen a los miembros."""

from __future__ import annotations

from dataclasses import dataclass

from ....shared.domain.errores import conflicto, no_encontrado, prohibido
from ...identidad.public_api import UsuariosQuery
from .puertos import ViajeRepositorio


@dataclass(frozen=True)
class MiembroContexto:
    miembro_id: str
    usuario_id: str
    viaje_id: str
    rol: str
    es_organizador: bool
    compartiendo_ubicacion: bool

    def to_dict(self) -> dict:
        return {"miembroId": self.miembro_id, "usuarioId": self.usuario_id, "viajeId": self.viaje_id, "rol": self.rol,
                "esOrganizador": self.es_organizador, "compartiendoUbicacion": self.compartiendo_ubicacion}


class MiembrosQuery:
    def __init__(self, viajes: ViajeRepositorio, usuarios: UsuariosQuery):
        self.viajes = viajes
        self.usuarios = usuarios

    async def contexto(self, viaje_id: str, usuario_id: str) -> MiembroContexto:
        """Sin membresía activa → 404 (no se filtra la existencia del viaje)."""
        v = await self.viajes.por_id(viaje_id)
        m = v.miembro_de(usuario_id) if v else None
        if not v or not m or not m.activo:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        return MiembroContexto(m.id, usuario_id, viaje_id, m.rol, m.es_organizador, m.compartiendo_ubicacion)

    async def _acceso_ubicaciones(self, viaje_id: str, usuario_id: str, *, bloquear: bool = False):
        cargar = self.viajes.para_actualizar if bloquear else self.viajes.por_id
        v = await cargar(viaje_id)
        m = v.miembro_de(usuario_id) if v else None
        if not v or not m or not m.activo or v.estado != "ACTIVO":
            raise prohibido("TIEMPO_REAL_VIAJE_NO_AUTORIZADO", "Ubicaciones no disponibles para este viaje")
        return v, m

    async def receptor_ubicaciones(self, viaje_id: str, usuario_id: str) -> str:
        _, miembro = await self._acceso_ubicaciones(viaje_id, usuario_id)
        return miembro.id

    async def publicacion_ubicacion(self, viaje_id: str, usuario_id: str, *, bloquear: bool = False) -> tuple[str, int]:
        _, m = await self._acceso_ubicaciones(viaje_id, usuario_id, bloquear=bloquear)
        if not m.compartiendo_ubicacion:
            raise prohibido("TIEMPO_REAL_UBICACION_DESACTIVADA", "Activá compartir ubicación primero")
        return m.id, m.consentimiento_generacion

    async def generacion_ubicaciones(self, viaje_id: str, usuario_id: str) -> tuple[str, dict[str, int]]:
        v, m = await self._acceso_ubicaciones(viaje_id, usuario_id)
        return m.id, {otro.id: otro.consentimiento_generacion for otro in v.miembros_activos if otro.compartiendo_ubicacion}

    async def estado_para_actualizar(self, viaje_id: str) -> str:
        v = await self.viajes.para_actualizar(viaje_id)
        if not v:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        return v.estado

    async def contexto_para_escritura(self, viaje_id: str, usuario_id: str) -> MiembroContexto:
        # Compartido por todas las escrituras HTTP del viaje, incluido el archivo.
        # Tras esperar el bloqueo, se vuelven a comprobar estado y rol actuales.
        v = await self.viajes.para_actualizar(viaje_id)
        m = v.miembro_de(usuario_id) if v else None
        if not v or not m or not m.activo:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        if v.estado != "ACTIVO":
            raise conflicto("NUCLEO_VIAJE_FINALIZADO", "El viaje está archivado y es de solo lectura")
        return MiembroContexto(m.id, usuario_id, viaje_id, m.rol, m.es_organizador, m.compartiendo_ubicacion)

    async def info(self, viaje_id: str) -> dict:
        v = await self.viajes.por_id(viaje_id)
        if not v:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        return {"id": v.id, "nombre": v.nombre, "monedaBase": v.moneda_base, "fechaInicio": v.fecha_inicio,
                "fechaFin": v.fecha_fin, "zonaHoraria": v.zona_horaria, "estado": v.estado}

    async def miembros_activos(self, viaje_id: str) -> list[dict]:
        v = await self.viajes.por_id(viaje_id)
        if not v:
            return []
        nombres = await self.usuarios.resumen([m.usuario_id for m in v.miembros_activos])
        return [{
            "id": m.id, "usuarioId": m.usuario_id, "nombre": nombres.get(m.usuario_id, {}).get("nombre", "—"),
            "email": nombres.get(m.usuario_id, {}).get("email", ""), "rol": m.rol,
            "compartiendoUbicacion": m.compartiendo_ubicacion,
        } for m in v.miembros_activos]

    async def ids_de_miembros(self, viaje_id: str) -> set[str]:
        v = await self.viajes.por_id(viaje_id)
        return {m.id for m in v.miembros_activos} if v else set()
