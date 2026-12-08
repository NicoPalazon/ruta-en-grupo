"""Modelos de respuesta (`response_model`) del módulo Finanzas (ADR 0018).

Montos en centavos enteros (nunca float), como en el dominio. Los parámetros del criterio
pueden ser montos (enteros) o porcentajes (con decimales): `int | float` conserva el tipo que
devuelve el dominio en lugar de convertir 500 en 500.0.
"""

from __future__ import annotations

from datetime import date

from ....shared.interface.http import Salida
from ..domain.dinero import TipoCriterio
from ..domain.gasto import EstadoLiquidacion


class CatalogoSalida(Salida):
    """Elemento de un catálogo (monedas, categorías, criterios): código estable + nombre visible."""

    codigo: str
    nombre: str


class CriterioSalida(Salida):
    tipo: TipoCriterio
    params: dict[str, int | float]


class MontoDeMiembro(Salida):
    miembro_id: str
    monto: int


class GastoSalida(Salida):
    id: str
    concepto: str
    fecha: date
    monto_total: int
    moneda: str
    categoria: str
    criterio: CriterioSalida
    actividad_id: str | None
    aportes: list[MontoDeMiembro]
    """Quién pagó (CU2)."""
    partes: list[MontoDeMiembro]
    """A quién le toca (CU2). Σ partes = Σ aportes = monto total."""
    registrado_por_miembro_id: str
    creado_en: str


class PaginaGastosSalida(Salida):
    items: list[GastoSalida]
    total: int
    limite: int
    desplazamiento: int


class SaldoDeMiembro(Salida):
    miembro_id: str
    nombre: str
    saldo: int


class DeudaSugerida(Salida):
    deudor_id: str
    acreedor_id: str
    monto: int
    deudor: str
    acreedor: str


class BalanceConOtro(Salida):
    otro_id: str
    monto: int
    nombre: str


class SaldosSalida(Salida):
    """«include» Recalculando saldos: todo es derivado, nada se guarda como verdad."""

    moneda_base: str
    saldos: list[SaldoDeMiembro]
    deudas_sugeridas: list[DeudaSugerida]
    mi_balance: list[BalanceConOtro]
    total_gastado: int
    simplificacion_habilitada: bool
    minimo_garantizado: bool


class SimplificacionSalida(Salida):
    habilitada: bool


class LiquidacionSalida(Salida):
    id: str
    deudor_id: str
    acreedor_id: str
    monto: int
    moneda: str
    fecha: date
    estado: EstadoLiquidacion
    registrada_por_miembro_id: str
