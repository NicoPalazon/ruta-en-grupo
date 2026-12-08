"""Agregado Gasto. "Pagar y deber son dos cosas distintas".

F1 Σ aportes = montoTotal · F2 Σ partes = montoTotal · F3 si no coinciden, no se guarda ·
F4 aportes y partes son de miembros del viaje · moneda = monedaBase hasta R3.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from ....shared.domain.errores import conflicto, invalido
from ....shared.domain.ids import uuid7
from .dinero import CriterioDivision


@dataclass
class AporteGasto:
    """«concepto asociativo» Gasto–MiembroViaje: quién pagó y cuánto."""

    miembro_id: str
    monto_pagado: int


@dataclass
class ParteGasto:
    """«concepto asociativo» Gasto–MiembroViaje: a quién le corresponde y cuánto."""

    id: str
    miembro_id: str
    monto_asignado: int


@dataclass
class Gasto:
    id: str
    viaje_id: str
    registrado_por_miembro_id: str
    creado_en: datetime
    concepto: str = ""
    fecha: str = ""
    monto_total: int = 0
    moneda: str = ""
    categoria: str = "OTRO"
    criterio: CriterioDivision | None = None
    actividad_id: str | None = None
    aportes: list[AporteGasto] = field(default_factory=list)
    partes: list[ParteGasto] = field(default_factory=list)
    eliminado: bool = False

    @staticmethod
    def registrar(viaje_id: str, por_miembro_id: str, ahora: datetime, miembros_del_viaje: set[str], moneda_base: str, **datos) -> Gasto:
        g = Gasto(uuid7(), viaje_id, por_miembro_id, ahora)
        g._aplicar(miembros_del_viaje, moneda_base, **datos)
        return g

    def modificar(self, miembros_del_viaje: set[str], moneda_base: str, **datos) -> None:
        if self.eliminado:
            raise conflicto("FINANZAS_GASTO_ELIMINADO", "El gasto fue eliminado")
        self._aplicar(miembros_del_viaje, moneda_base, **datos)

    def eliminar(self) -> None:
        self.eliminado = True

    def _aplicar(self, miembros_del_viaje: set[str], moneda_base: str, *, concepto: str, fecha: str, monto_total: int, moneda: str,
                 categoria: str, aportes: list[tuple[str, int]], participantes: list[str], criterio: CriterioDivision,
                 actividad_id: str | None = None) -> None:
        """Valida y recalcula aportes y partes. Todo o nada."""
        if not concepto.strip():
            raise invalido("FINANZAS_CONCEPTO_REQUERIDO", "El gasto necesita un concepto")
        if monto_total <= 0:
            raise invalido("FINANZAS_MONTO_INVALIDO", "El monto debe ser mayor a 0 (en centavos)")
        if moneda != moneda_base:
            raise invalido("FINANZAS_MONEDA_DISTINTA", f"Por ahora los gastos van en la moneda del viaje ({moneda_base})")
        if not aportes:
            raise invalido("FINANZAS_SIN_PAGADOR", "Indicá quién pagó")  # CU2 2.1
        if not participantes:
            raise invalido("FINANZAS_SIN_PARTICIPANTES", "Indicá quiénes participaron")  # CU2 3.1
        if any(m not in miembros_del_viaje for m in [a for a, _ in aportes] + participantes):
            raise invalido("FINANZAS_MIEMBRO_AJENO", "Hay personas que no pertenecen al viaje")  # F4
        por_miembro: dict[str, int] = {}
        for mid, monto in aportes:  # varios aportes de la misma persona se consolidan
            if monto <= 0:
                raise invalido("FINANZAS_MONTO_INVALIDO", "Cada aporte debe ser mayor a 0")
            por_miembro[mid] = por_miembro.get(mid, 0) + monto
        suma_aportes = sum(por_miembro.values())
        if suma_aportes != monto_total:  # F1 / CU2 excepción 6.1
            raise invalido("FINANZAS_DISTRIBUCION_INVALIDA", "Lo pagado no coincide con el total", diferencia=monto_total - suma_aportes, campo="aportes")
        partes = criterio.distribuir(monto_total, participantes)
        if sum(p.monto for p in partes) != monto_total:  # F2: defensa en profundidad
            raise invalido("FINANZAS_DISTRIBUCION_INVALIDA", "La división no coincide con el total", campo="partes")
        self.concepto, self.fecha, self.monto_total, self.moneda = concepto.strip(), fecha, monto_total, moneda
        self.categoria, self.criterio, self.actividad_id = categoria, criterio, actividad_id
        self.aportes = [AporteGasto(m, v) for m, v in por_miembro.items()]
        # La participación se conserva aunque el redondeo o el criterio asignen cero.
        self.partes = [ParteGasto(uuid7(), p.miembro_id, p.monto) for p in partes]

    def validar_distribucion(self) -> bool:
        return sum(a.monto_pagado for a in self.aportes) == self.monto_total == sum(p.monto_asignado for p in self.partes)


EstadoLiquidacion = Literal["REGISTRADA", "ANULADA"]


@dataclass
class Liquidacion:
    """Pago registrado entre deudor y acreedor (se salda por fuera de la app)."""

    id: str
    viaje_id: str
    deudor_id: str
    acreedor_id: str
    monto: int
    moneda: str
    fecha: str
    estado: EstadoLiquidacion
    registrada_por_miembro_id: str

    @staticmethod
    def registrar(viaje_id: str, deudor_id: str, acreedor_id: str, monto: int, moneda: str, fecha: str, por: str, miembros: set[str]) -> Liquidacion:
        if deudor_id == acreedor_id:
            raise invalido("FINANZAS_LIQUIDACION_MISMA_PERSONA", "Deudor y acreedor deben ser distintos")
        if deudor_id not in miembros or acreedor_id not in miembros:
            raise invalido("FINANZAS_MIEMBRO_AJENO", "Hay personas que no pertenecen al viaje")
        if monto <= 0:
            raise invalido("FINANZAS_MONTO_INVALIDO", "El monto debe ser mayor a 0")
        return Liquidacion(uuid7(), viaje_id, deudor_id, acreedor_id, monto, moneda, fecha, "REGISTRADA", por)

    @property
    def vigente(self) -> bool:
        return self.estado == "REGISTRADA"

    def anular(self) -> None:
        if not self.vigente:
            raise conflicto("FINANZAS_LIQUIDACION_ANULADA", "La liquidación ya fue anulada")
        self.estado = "ANULADA"

    def to_dict(self) -> dict:
        return {"id": self.id, "deudorId": self.deudor_id, "acreedorId": self.acreedor_id, "monto": self.monto, "moneda": self.moneda,
                "fecha": self.fecha, "estado": self.estado, "registradaPorMiembroId": self.registrada_por_miembro_id}
