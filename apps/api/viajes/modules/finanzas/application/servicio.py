"""Casos de uso del CU2 · Registrando y dividiendo un gasto, «include» Recalculando saldos y Saldando deudas."""

from __future__ import annotations

import asyncio

from ....shared.application.puertos import PublicadorEventos, UnidadDeTrabajo
from ....shared.domain.errores import invalido, no_encontrado, prohibido
from ....shared.domain.reloj import ahora, hoy_iso
from ...nucleo.public_api import MiembroContexto, MiembrosQuery
from ...planificacion.public_api import PlanificacionQuery
from ..domain.dinero import Parte, balance_entre, calcular_saldos, crear_criterio, simplificar_deudas, simplificar_deudas_optimas
from ..domain.gasto import Gasto, Liquidacion
from .catalogos import ClasificacionesService
from .puertos import ConfiguracionFinancieraDelViaje, GastoRepositorio, LiquidacionRepositorio


def vista_gasto(g: Gasto) -> dict:
    assert g.criterio
    return {"id": g.id, "concepto": g.concepto, "fecha": g.fecha, "montoTotal": g.monto_total, "moneda": g.moneda, "categoria": g.categoria,
            "criterio": {"tipo": g.criterio.tipo, "params": g.criterio.params()}, "actividadId": g.actividad_id,
            "aportes": [{"miembroId": a.miembro_id, "monto": a.monto_pagado} for a in g.aportes],
            "partes": [{"miembroId": p.miembro_id, "monto": p.monto_asignado} for p in g.partes],
            "registradoPorMiembroId": g.registrado_por_miembro_id, "creadoEn": g.creado_en.isoformat()}


class FinanzasService:
    def __init__(self, gastos: GastoRepositorio, liquidaciones: LiquidacionRepositorio,
                 miembros: MiembrosQuery, planificacion: PlanificacionQuery, uow: UnidadDeTrabajo,
                 bus: PublicadorEventos, simplificacion: ConfiguracionFinancieraDelViaje, catalogos: ClasificacionesService):
        self.gastos, self.liquidaciones = gastos, liquidaciones
        self.miembros, self.planificacion, self.uow, self.bus = miembros, planificacion, uow, bus
        self.simplificacion, self.catalogos = simplificacion, catalogos

    async def _contexto(self, viaje_id: str) -> tuple[set[str], str]:
        return await self.miembros.ids_de_miembros(viaje_id), (await self.miembros.info(viaje_id))["monedaBase"]

    async def _validar_actividad(self, viaje_id: str, actividad_id: str | None) -> None:
        if actividad_id and not await self.planificacion.existe_actividad(viaje_id, actividad_id):
            raise no_encontrado("PLANIFICACION_ACTIVIDAD_NO_ENCONTRADA", "La actividad no existe en este viaje")

    async def _gasto(self, viaje_id: str, id: str) -> Gasto:
        g = await self.gastos.por_id(viaje_id, id)
        if not g or g.eliminado:
            raise no_encontrado("FINANZAS_GASTO_NO_ENCONTRADO", "Gasto no encontrado")
        return g

    @staticmethod
    def _puede_editar(ctx: MiembroContexto, g: Gasto) -> None:
        if not ctx.es_organizador and g.registrado_por_miembro_id != ctx.miembro_id:
            raise prohibido("FINANZAS_GASTO_AJENO", "Solo quien registró el gasto o el organizador pueden modificarlo")

    async def _confirmar(self, viaje_id: str, id: str) -> None:
        await self.uow.confirmar()
        await self.bus.publicar("gasto.cambiado", viaje_id, id)
        await self.bus.publicar("saldos.actualizados", viaje_id)

    @staticmethod
    def _datos(d: dict) -> dict:
        return {**{k: v for k, v in d.items() if k != "criterio"}, "criterio": crear_criterio(d["criterio"]["tipo"], d["criterio"]["params"])}

    async def registrar_gasto(self, ctx: MiembroContexto, datos: dict) -> dict:
        miembros, moneda_base = await self._contexto(ctx.viaje_id)
        await self.catalogos.validar(datos["categoria"], datos["criterio"]["tipo"])
        await self._validar_actividad(ctx.viaje_id, datos.get("actividad_id"))
        g = Gasto.registrar(ctx.viaje_id, ctx.miembro_id, ahora(), miembros, moneda_base, **self._datos(datos))
        await self.gastos.guardar(g)
        await self._confirmar(ctx.viaje_id, g.id)
        return vista_gasto(g)

    async def modificar_gasto(self, ctx: MiembroContexto, id: str, datos: dict) -> dict:
        g = await self._gasto(ctx.viaje_id, id)
        self._puede_editar(ctx, g)
        miembros, moneda_base = await self._contexto(ctx.viaje_id)
        await self.catalogos.validar(datos["categoria"], datos["criterio"]["tipo"])
        await self._validar_actividad(ctx.viaje_id, datos.get("actividad_id"))
        g.modificar(miembros, moneda_base, **self._datos(datos))
        await self.gastos.guardar(g)
        await self._confirmar(ctx.viaje_id, g.id)
        return vista_gasto(g)

    async def eliminar_gasto(self, ctx: MiembroContexto, id: str) -> None:
        g = await self._gasto(ctx.viaje_id, id)
        self._puede_editar(ctx, g)
        g.eliminar()
        await self.gastos.guardar(g)
        await self._confirmar(ctx.viaje_id, g.id)

    async def listar_gastos(self, viaje_id: str) -> list[dict]:
        return [vista_gasto(g) for g in await self.gastos.de_viaje(viaje_id)]

    async def historial_gastos(self, ctx: MiembroContexto, propios: bool, texto: str, categoria: str | None,
                               desde: str | None, hasta: str | None, limite: int, desplazamiento: int) -> dict:
        if desde and hasta and desde > hasta:
            raise invalido("FINANZAS_FECHAS_INVALIDAS", "La fecha desde no puede ser posterior a hasta")
        if categoria is not None:
            await self.catalogos.validar_categoria(categoria)
        # La identidad viene de la membresía autenticada, nunca de un ID enviado por la UI.
        items, total = await self.gastos.pagina(ctx.viaje_id, ctx.miembro_id if propios else None,
                                               texto.strip(), categoria, desde, hasta, limite, desplazamiento)
        return {"items": [vista_gasto(g) for g in items], "total": total,
                "limite": limite, "desplazamiento": desplazamiento}

    async def detalle_gasto(self, viaje_id: str, id: str) -> dict:
        return vista_gasto(await self._gasto(viaje_id, id))

    async def saldos(self, ctx: MiembroContexto) -> dict:
        """«include» Recalculando saldos: /saldo es derivado, nunca persistido como verdad (F5)."""
        gs = await self.gastos.de_viaje(ctx.viaje_id)
        ls = [l for l in await self.liquidaciones.de_viaje(ctx.viaje_id) if l.vigente]
        miembros = await self.miembros.miembros_activos(ctx.viaje_id)
        saldos = calcular_saldos(
            [m["id"] for m in miembros],
            [Parte(a.miembro_id, a.monto_pagado) for g in gs for a in g.aportes],
            [Parte(p.miembro_id, p.monto_asignado) for g in gs for p in g.partes],
            [(l.deudor_id, l.acreedor_id, l.monto) for l in ls],
        )
        habilitada = await self.simplificacion.habilitada(ctx.viaje_id)
        # El cálculo intensivo no se ejecuta directamente en el event loop de la API.
        deudas = await asyncio.to_thread(simplificar_deudas_optimas, saldos) if habilitada else simplificar_deudas(saldos)
        nombre = {m["id"]: m["nombre"] for m in miembros}
        return {
            "monedaBase": (await self.miembros.info(ctx.viaje_id))["monedaBase"],
            "saldos": [{"miembroId": m, "nombre": nombre.get(m, "(ex miembro)"), "saldo": s} for m, s in saldos.items()],
            "deudasSugeridas": [{"deudorId": d, "acreedorId": a, "monto": x, "deudor": nombre.get(d, "—"), "acreedor": nombre.get(a, "—")} for d, a, x in deudas],
            "miBalance": [{"otroId": o, "monto": x, "nombre": nombre.get(o, "—")} for o, x in balance_entre(ctx.miembro_id, deudas)],
            "totalGastado": sum(g.monto_total for g in gs),
            "simplificacionHabilitada": habilitada,
            "minimoGarantizado": habilitada,
        }

    async def configurar_simplificacion(self, ctx: MiembroContexto, habilitada: bool) -> dict:
        if not ctx.es_organizador:
            raise prohibido("PERMISO_SOLO_ORGANIZADOR", "Solo el organizador puede cambiar la simplificación")
        # Validar el límite con el historial completo antes de guardar la preferencia.
        if habilitada:
            actual = await self.saldos(ctx)
            await asyncio.to_thread(simplificar_deudas_optimas, {s["miembroId"]: s["saldo"] for s in actual["saldos"]})
        await self.simplificacion.guardar(ctx, habilitada)
        await self.uow.confirmar()
        await self.bus.publicar("saldos.actualizados", ctx.viaje_id)
        return {"habilitada": habilitada}

    async def registrar_liquidacion(self, ctx: MiembroContexto, deudor_id: str, acreedor_id: str, monto: int, fecha: str | None) -> dict:
        miembros, moneda_base = await self._contexto(ctx.viaje_id)
        if not ctx.es_organizador and ctx.miembro_id not in (deudor_id, acreedor_id):
            raise prohibido("FINANZAS_LIQUIDACION_AJENA", "Solo las partes o el organizador pueden registrar este pago")
        l = Liquidacion.registrar(ctx.viaje_id, deudor_id, acreedor_id, monto, moneda_base, fecha or hoy_iso(), ctx.miembro_id, miembros)
        await self.liquidaciones.guardar(l)
        await self._confirmar(ctx.viaje_id, l.id)
        return l.to_dict()

    async def anular_liquidacion(self, ctx: MiembroContexto, id: str) -> None:
        l = await self.liquidaciones.por_id(ctx.viaje_id, id)
        if not l:
            raise no_encontrado("FINANZAS_LIQUIDACION_NO_ENCONTRADA", "Liquidación no encontrada")
        if not ctx.es_organizador and l.registrada_por_miembro_id != ctx.miembro_id:
            raise prohibido("FINANZAS_LIQUIDACION_AJENA", "Solo quien la registró o el organizador pueden anularla")
        l.anular()
        await self.liquidaciones.guardar(l)
        await self._confirmar(ctx.viaje_id, l.id)

    async def listar_liquidaciones(self, viaje_id: str) -> list[dict]:
        return [l.to_dict() for l in await self.liquidaciones.de_viaje(viaje_id)]
