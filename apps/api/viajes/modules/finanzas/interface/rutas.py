from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.infrastructure.db import sesion
from ....shared.infrastructure.eventos import bus
from ....shared.infrastructure.plataforma import con_idempotencia
from ....shared.infrastructure.uow import SqlUnidadDeTrabajo
from ....shared.interface.http import Entrada
from ...nucleo.http_api import configuracion_viaje, miembro_actual, miembros_query, organizador_actual
from ...nucleo.public_api import MiembroContexto, MiembrosQuery
from ...planificacion.http_api import planificacion_query
from ...planificacion.public_api import PlanificacionQuery
from ..application.servicio import FinanzasService
from ..infrastructure.configuracion import ConfiguracionViajeLocal
from ..infrastructure.repositorios import SqlGastoRepositorio, SqlLiquidacionRepositorio
from .catalogos import clasificaciones_service
from .esquemas import GastoSalida, LiquidacionSalida, PaginaGastosSalida, SaldosSalida, SimplificacionSalida

router = APIRouter(prefix="/viajes/{viajeId}", tags=["finanzas"])


def finanzas_service(s: AsyncSession = Depends(sesion), mq: MiembrosQuery = Depends(miembros_query),
                     pq: PlanificacionQuery = Depends(planificacion_query)) -> FinanzasService:
    return FinanzasService(SqlGastoRepositorio(s), SqlLiquidacionRepositorio(s), mq, pq,
                           SqlUnidadDeTrabajo(s), bus, ConfiguracionViajeLocal(configuracion_viaje(s)), clasificaciones_service(s))


Svc = FinanzasService
Centavos = int


class AporteIn(Entrada):
    miembro_id: str
    monto: Centavos = Field(gt=0)


class CriterioIn(Entrada):
    tipo: str = Field(default="IGUALITARIA", min_length=1, max_length=40)
    params: dict[str, float] = Field(default_factory=dict)


class RegistrarGasto(Entrada):
    concepto: str = Field(min_length=1, max_length=200)
    fecha: date
    monto_total: Centavos = Field(gt=0, description="En centavos")
    moneda: str = Field(pattern=r"^[A-Z]{3}$")
    categoria: str = Field(default="OTRO", min_length=1, max_length=40)
    aportes: list[AporteIn] = Field(min_length=1)
    participantes: list[str] = Field(min_length=1)
    criterio: CriterioIn = Field(default_factory=CriterioIn)
    actividad_id: str | None = None

    def a_datos(self) -> dict:
        return {"concepto": self.concepto, "fecha": self.fecha.isoformat(), "monto_total": self.monto_total, "moneda": self.moneda,
                "categoria": self.categoria, "aportes": [(a.miembro_id, a.monto) for a in self.aportes], "participantes": self.participantes,
                "criterio": self.criterio.model_dump(), "actividad_id": self.actividad_id}


class RegistrarLiquidacion(Entrada):
    deudor_id: str
    acreedor_id: str
    monto: Centavos = Field(gt=0)
    fecha: date | None = None


class Simplificacion(Entrada):
    habilitada: bool


@router.put("/saldos/simplificacion", response_model=SimplificacionSalida, summary="Activar el plan mínimo de pagos para todo el grupo")
async def simplificacion(b: Simplificacion, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(finanzas_service)):
    return await s.configurar_simplificacion(m, b.habilitada)


@router.get("/gastos", response_model=list[GastoSalida], summary="Gastos del viaje")
async def gastos(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service)):
    return await s.listar_gastos(m.viaje_id)


@router.get("/gastos/historial", response_model=PaginaGastosSalida, summary="Historial filtrado y paginado; vista personal por defecto")
async def historial(
    vista: Literal["propios", "todos"] = "propios",
    texto: str = Query(default="", max_length=200),
    categoria: str | None = Query(default=None, min_length=1, max_length=40),
    desde: date | None = None, hasta: date | None = None,
    limite: int = Query(default=25, ge=1, le=100), desplazamiento: int = Query(default=0, ge=0),
    m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service),
):
    return await s.historial_gastos(m, vista == "propios", texto, categoria,
                                   desde.isoformat() if desde else None, hasta.isoformat() if hasta else None,
                                   limite, desplazamiento)


@router.get("/gastos/{id}", response_model=GastoSalida, summary="Detalle de un gasto")
async def gasto(id: str, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service)):
    return await s.detalle_gasto(m.viaje_id, id)


@router.post("/gastos", status_code=201, response_model=GastoSalida, summary="Registrar y dividir un gasto (CU2). Admite Idempotency-Key.")
async def registrar(b: RegistrarGasto, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service),
                    db: AsyncSession = Depends(sesion), idempotency_key: str | None = Header(default=None)):
    clave = f"gasto:{m.viaje_id}:{idempotency_key}" if idempotency_key else None
    return await con_idempotencia(db, clave, m.usuario_id, lambda: s.registrar_gasto(m, b.a_datos()))


@router.put("/gastos/{id}", response_model=GastoSalida, summary="Corregir un gasto")
async def modificar(id: str, b: RegistrarGasto, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service)):
    return await s.modificar_gasto(m, id, b.a_datos())


@router.delete("/gastos/{id}", status_code=204)
async def eliminar(id: str, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service)):
    await s.eliminar_gasto(m, id)
    return Response(status_code=204)


@router.get("/saldos", response_model=SaldosSalida, summary="Saldos, deudas sugeridas y mi balance («include» Recalculando saldos)")
async def saldos(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service)):
    return await s.saldos(m)


@router.get("/liquidaciones", response_model=list[LiquidacionSalida], summary="Pagos registrados entre integrantes")
async def liquidaciones(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service)):
    return await s.listar_liquidaciones(m.viaje_id)


@router.post("/liquidaciones", status_code=201, response_model=LiquidacionSalida, summary="Saldando deudas")
async def liquidar(b: RegistrarLiquidacion, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service),
                   db: AsyncSession = Depends(sesion), idempotency_key: str | None = Header(default=None)):
    clave = f"liq:{m.viaje_id}:{idempotency_key}" if idempotency_key else None
    return await con_idempotencia(db, clave, m.usuario_id, lambda: s.registrar_liquidacion(
        m, b.deudor_id, b.acreedor_id, b.monto, b.fecha.isoformat() if b.fecha else None))


@router.post("/liquidaciones/{id}/anular", status_code=204)
async def anular(id: str, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(finanzas_service)):
    await s.anular_liquidacion(m, id)
    return Response(status_code=204)
