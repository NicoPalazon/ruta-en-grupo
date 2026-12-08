from __future__ import annotations

from collections.abc import Awaitable, Callable

from ....shared.application.puertos import PublicadorEventos, TipoEventoViaje, UnidadDeTrabajo
from ....shared.domain.errores import conflicto, invalido, no_encontrado, prohibido
from ....shared.domain.reloj import ahora
from ...finanzas.public_api import MonedasDelSistema
from ...identidad.public_api import UsuarioAutenticado
from ..domain.enlace_invitacion import EnlaceInvitacion
from ..domain.viaje import Viaje
from .miembros import MiembroContexto, MiembrosQuery
from .puertos import (
    CatalogoLugaresMapa,
    EnlaceInvitacionRepositorio,
    RevocacionUbicaciones,
    SaldosDelViaje,
    ViajeRepositorio,
)


def vista_viaje(v: Viaje) -> dict:
    return {"id": v.id, "nombre": v.nombre, "descripcion": v.descripcion, "fechaInicio": v.fecha_inicio,
            "fechaFin": v.fecha_fin, "monedaBase": v.moneda_base, "zonaHoraria": v.zona_horaria, "estado": v.estado}


class ViajesService:
    def __init__(self, viajes: ViajeRepositorio, miembros: MiembrosQuery, uow: UnidadDeTrabajo, bus: PublicadorEventos, max_miembros: int,
                 enlaces: EnlaceInvitacionRepositorio, saldos: SaldosDelViaje, monedas: MonedasDelSistema,
                 ubicaciones: RevocacionUbicaciones, lugares: CatalogoLugaresMapa,
                 fuera_del_periodo: Callable[[str, str, str], Awaitable[list[str]]],
                 leer_decision: Callable[[str, str], Awaitable[dict]]):
        self.viajes = viajes
        self.miembros, self.uow, self.bus = miembros, uow, bus
        self.max_miembros = max_miembros
        self.enlaces, self.saldos, self.monedas = enlaces, saldos, monedas
        self.ubicaciones = ubicaciones
        self.lugares = lugares
        self.fuera_del_periodo = fuera_del_periodo
        self.leer_decision = leer_decision

    async def _cargar(self, id: str) -> Viaje:
        v = await self.viajes.por_id(id)
        if not v:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        return v

    async def crear(self, u: UsuarioAutenticado, *, lugar_inicial_mapa_id: int | None = None, **datos) -> dict:
        await self.monedas.validar(datos["moneda_base"])
        if lugar_inicial_mapa_id is not None and not await self.lugares.por_id(lugar_inicial_mapa_id):
            raise invalido("NUCLEO_LUGAR_MAPA_INVALIDO", "Elegí un lugar de las sugerencias del mapa")
        v = Viaje.crear(creador_usuario_id=u.id, ahora=ahora(), lugar_inicial_mapa_id=lugar_inicial_mapa_id, **datos)
        await self.viajes.guardar(v)
        await self.uow.confirmar()
        return await self.detalle(v.id, u.id)

    async def mis_viajes(self, usuario_id: str) -> list[dict]:
        return [{**vista_viaje(v), "miRol": v.miembro_de(usuario_id).rol, "cantidadMiembros": len(v.miembros_activos),
                 "compartiendoUbicacion": v.estado == "ACTIVO" and v.miembro_de(usuario_id).compartiendo_ubicacion}
                for v in await self.viajes.de_usuario(usuario_id)]

    async def detalle(self, viaje_id: str, usuario_id: str) -> dict:
        ctx = await self.miembros.contexto(viaje_id, usuario_id)
        v = await self._cargar(viaje_id)
        miembros = await self.miembros.miembros_activos(viaje_id)
        lugar = await self.lugares.por_id(v.lugar_inicial_mapa_id) if v.lugar_inicial_mapa_id is not None else None
        return {**vista_viaje(v), "yo": ctx.to_dict(), "miembros": miembros, "invitacionesPendientes": [],
                "lugarInicialMapa": lugar}

    async def aplicar_fechas(self, ctx: MiembroContexto, decision_id: str) -> dict:
        decision = await self.leer_decision(ctx.viaje_id, decision_id)
        if decision["tipo"] != "FECHAS":
            raise invalido("NUCLEO_DECISION_FECHAS", "Elegí una decisión de fechas")
        return await self.definir_periodo(ctx, decision["desde"], decision["hasta"])

    async def definir_periodo(self, ctx: MiembroContexto, desde: str, hasta: str) -> dict:
        v = await self._cargar(ctx.viaje_id)
        v.definir_periodo(desde, hasta)
        afuera = await self.fuera_del_periodo(ctx.viaje_id, desde, hasta)
        if afuera:
            raise conflicto("NUCLEO_ACTIVIDADES_FUERA_DEL_PERIODO",
                            "Reprogramá las actividades que quedarían afuera: " + ", ".join(afuera))
        await self._guardar(v, "itinerario.cambiado")
        return vista_viaje(v)

    async def finalizar(self, ctx: MiembroContexto) -> dict:
        v = await self.viajes.para_actualizar(ctx.viaje_id)
        if not v or not v.miembro(ctx.miembro_id).es_organizador:
            raise prohibido("PERMISO_SOLO_ORGANIZADOR", "Solo el organizador puede archivar")
        if not await self.saldos.esta_saldado(ctx.viaje_id):
            raise conflicto("NUCLEO_DEUDAS_PENDIENTES", "Saldá todas las deudas antes de archivar el viaje")
        v.finalizar()
        await self._revocar_ubicacion(v, retiro=True)
        return vista_viaje(v)

    async def abandonar(self, ctx: MiembroContexto) -> None:
        # El mismo bloqueo coordina gastos/pagos y salida; el saldo se lee después.
        v = await self.viajes.para_actualizar(ctx.viaje_id)
        if not v:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        saldo = await self.saldos.saldo_de(ctx.viaje_id, ctx.miembro_id)
        v.abandonar(ctx.usuario_id, saldo)
        m = v.miembro_de(ctx.usuario_id)
        await self._revocar_ubicacion(v, m.id, m.consentimiento_generacion, retiro=True)

    async def expulsar(self, ctx: MiembroContexto, miembro_id: str) -> None:
        v = await self.viajes.para_actualizar(ctx.viaje_id)
        if not v:
            raise no_encontrado("NUCLEO_VIAJE_NO_ENCONTRADO", "Viaje no encontrado")
        m = v.miembro(miembro_id)
        saldo = await self.saldos.saldo_de(v.id, m.id)
        v.expulsar(ctx.miembro_id, m.id, saldo)
        await self._revocar_ubicacion(v, m.id, m.consentimiento_generacion, retiro=True)

    async def promover(self, ctx: MiembroContexto, miembro_id: str) -> None:
        v = await self.viajes.para_actualizar(ctx.viaje_id)
        v.transferir_organizacion(ctx.miembro_id, miembro_id)
        await self._guardar(v, "miembro.actualizado", miembro_id)

    # ---------- Invitaciones (actor Invitado) ----------

    async def ver_invitacion(self, token: str) -> dict:
        """Vista pública del enlace (antes de iniciar sesión). Next.js la usa para el SSR y los metadatos."""
        enlace = await self.enlaces.por_token(token)
        if not enlace:
            raise no_encontrado("NUCLEO_INVITACION_NO_ENCONTRADA", "Pedile al organizador el enlace general del viaje")
        v = await self._cargar(enlace.viaje_id)
        return {"viaje": {"id": v.id, "nombre": v.nombre, "fechaInicio": v.fecha_inicio, "fechaFin": v.fecha_fin},
                "email": None, "tipo": "ENLACE", "estado": "CANCELADA" if enlace.revocado else "PENDIENTE",
                "vigente": enlace.vigente(ahora()) and v.estado == "ACTIVO",
                "fechaVencimiento": enlace.vence_en.isoformat(), "cantidadMiembros": len(v.miembros_activos)}

    async def enlace_de_viaje(self, ctx: MiembroContexto) -> dict | None:
        e = await self.enlaces.por_viaje(ctx.viaje_id)
        if not e:
            return None
        datos = e.to_dict(ahora())
        v = await self._cargar(ctx.viaje_id)
        datos["vigente"] = datos["vigente"] and v.estado == "ACTIVO"
        return datos

    async def crear_enlace(self, ctx: MiembroContexto) -> dict:
        v = await self.viajes.para_actualizar(ctx.viaje_id)
        if not v or v.estado != "ACTIVO":
            raise conflicto("NUCLEO_VIAJE_FINALIZADO", "Solo se puede invitar a un viaje activo")
        e = EnlaceInvitacion.crear(ctx.viaje_id, ctx.miembro_id, ahora())
        await self.enlaces.guardar(e)
        await self.uow.confirmar()
        return e.to_dict(ahora())

    async def revocar_enlace(self, ctx: MiembroContexto) -> None:
        await self.viajes.para_actualizar(ctx.viaje_id)
        e = await self.enlaces.por_viaje(ctx.viaje_id)
        if e:
            e.revocado = True
            await self.enlaces.guardar(e)
            await self.uow.confirmar()

    async def unirse_por_enlace(self, token: str, u: UsuarioAutenticado) -> dict:
        e = await self.enlaces.por_token(token)
        if not e:
            raise no_encontrado("NUCLEO_INVITACION_NO_ENCONTRADA", "Pedile al organizador el enlace general del viaje")
        v = await self.viajes.para_actualizar(e.viaje_id)
        # Gestión, revocación y altas comparten la exclusión del viaje.
        e = await self.enlaces.por_token(token)
        if not e or not v:
            raise conflicto("NUCLEO_ENLACE_NO_VIGENTE", "El enlace fue reemplazado. Pedile uno nuevo al organizador")
        e.asegurar_vigente(ahora())
        if v.estado != "ACTIVO":
            raise conflicto("NUCLEO_VIAJE_FINALIZADO", "El viaje ya finalizó")
        existente = v.miembro_de(u.id)
        if existente and existente.activo:
            return {"viajeId": v.id, "miembroId": existente.id}
        m = v.agregar_miembro(u.id, self.max_miembros, ahora())
        await self.viajes.guardar(v)
        await self.uow.confirmar()
        await self.bus.publicar("miembro.unido", v.id, m.id)
        return {"viajeId": v.id, "miembroId": m.id}

    # ---------- MiembroViaje ----------

    async def cambiar_ubicacion(self, ctx: MiembroContexto, activar: bool) -> dict:
        v = await self.viajes.para_actualizar(ctx.viaje_id)
        if not v or v.estado != "ACTIVO":
            raise conflicto("NUCLEO_VIAJE_FINALIZADO", "El viaje está archivado y es de solo lectura")
        m = v.miembro(ctx.miembro_id)
        if activar != m.compartiendo_ubicacion:
            if activar:
                m.activar_ubicacion()
                await self._guardar(v, "miembro.actualizado", m.id)
            else:
                m.desactivar_ubicacion()
                await self._revocar_ubicacion(v, m.id, m.consentimiento_generacion)
        return {"compartiendoUbicacion": m.compartiendo_ubicacion}

    async def _revocar_ubicacion(self, v: Viaje, miembro_id: str | None = None,
                                 generacion: int = 0, *, retiro: bool = False) -> None:
        await self.viajes.guardar(v)
        await self.ubicaciones.eliminar(v.id, miembro_id)
        # Antes del commit se frena la salida local. El UPSERT usa el mismo bloqueo de viaje.
        self.ubicaciones.pausar(v.id)
        try:
            await self.uow.confirmar()
            self.ubicaciones.revocar(v.id, miembro_id, generacion, retiro)
        finally:
            self.ubicaciones.reanudar(v.id)
        await self.bus.publicar("miembro.actualizado", v.id, miembro_id)

    async def _guardar(self, v: Viaje, evento: TipoEventoViaje, id: str | None = None) -> None:
        await self.viajes.guardar(v)
        await self.uow.confirmar()
        await self.bus.publicar(evento, v.id, id)
