"""Dinero, criterios de división (Strategy), saldos derivados y simplificación de deudas.

Los montos son SIEMPRE enteros en unidades menores (centavos). Nunca float. CONTEXT.md §7.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from ....shared.domain.errores import invalido

TipoCriterio = Literal["IGUALITARIA", "POR_MONTO", "POR_PORCENTAJE"]


def _criterio_invalido(msg: str):
    return invalido("FINANZAS_CRITERIO_INVALIDO", msg)


@dataclass(frozen=True)
class Parte:
    miembro_id: str
    monto: int


def repartir_proporcional(total: int, pesos: list[tuple[str, float]]) -> list[Parte]:
    """Método del mayor resto: la suma de las partes es SIEMPRE exactamente `total`."""
    suma = sum(p for _, p in pesos)
    if not math.isfinite(suma) or suma <= 0:
        raise _criterio_invalido("La suma de pesos debe ser positiva y finita")
    base = []
    for mid, p in pesos:
        exacto = total * p / suma
        if not math.isfinite(exacto):
            raise _criterio_invalido("Los parámetros exceden el rango del cálculo de reparto")
        piso = int(exacto)
        base.append([mid, piso, exacto - piso])
    faltante = total - sum(b[1] for b in base)
    for b in sorted(base, key=lambda b: (-b[2], b[0])):
        if faltante <= 0:
            break
        b[1] += 1
        faltante -= 1
    return [Parte(mid, monto) for mid, monto, _ in base]


class CriterioDivision(ABC):
    """Abstracta. Mismo mensaje distribuir(), distinto comportamiento. Agregar un criterio no toca Gasto."""

    tipo: TipoCriterio

    @abstractmethod
    def distribuir(self, total: int, participantes: list[str]) -> list[Parte]: ...

    def params(self) -> dict[str, float]:
        return {}

    @staticmethod
    def _validar(total: int, participantes: list[str]) -> list[str]:
        if total <= 0:
            raise invalido("FINANZAS_MONTO_INVALIDO", "montoTotal debe ser mayor a 0")
        if not participantes:
            raise _criterio_invalido("El gasto necesita al menos un participante")
        if len(set(participantes)) != len(participantes):
            raise _criterio_invalido("Hay participantes repetidos")
        return sorted(participantes)  # orden estable: reparto de centavos determinístico


class DivisionIgualitaria(CriterioDivision):
    tipo: TipoCriterio = "IGUALITARIA"

    def distribuir(self, total: int, participantes: list[str]) -> list[Parte]:
        ps = self._validar(total, participantes)
        base, resto = divmod(total, len(ps))
        return [Parte(mid, base + (1 if i < resto else 0)) for i, mid in enumerate(ps)]


class _ConParams(CriterioDivision):
    def __init__(self, valores: dict[str, float]):
        self.valores = dict(valores)

    def params(self) -> dict[str, float]:
        return dict(self.valores)

    def _validar(self, total: int, participantes: list[str]) -> list[str]:
        ps = super()._validar(total, participantes)
        if set(self.valores) != set(ps):
            raise _criterio_invalido("Los parámetros deben corresponder exactamente a quienes participan")
        if any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in self.valores.values()):
            raise _criterio_invalido("Los parámetros deben ser números finitos")
        return ps


class DivisionPorMonto(_ConParams):
    tipo: TipoCriterio = "POR_MONTO"

    def distribuir(self, total: int, participantes: list[str]) -> list[Parte]:
        ps = self._validar(total, participantes)
        partes = []
        for mid in ps:
            m = self.valores.get(mid)
            if m is None or m < 0 or int(m) != m:
                raise _criterio_invalido(f"Monto inválido para {mid}")
            partes.append(Parte(mid, int(m)))
        if sum(p.monto for p in partes) != total:
            raise _criterio_invalido("La suma de los montos por persona no coincide con el total")
        return partes


class DivisionPorPorcentaje(_ConParams):
    tipo: TipoCriterio = "POR_PORCENTAJE"

    def distribuir(self, total: int, participantes: list[str]) -> list[Parte]:
        ps = self._validar(total, participantes)
        pesos = []
        for mid in ps:
            p = self.valores.get(mid)
            if p is None or p < 0:
                raise _criterio_invalido(f"Porcentaje inválido para {mid}")
            pesos.append((mid, float(p)))
        # Misma suma decimal exacta que NUMERIC en PostgreSQL, incluso para fracciones pequeñas.
        suma = sum(Fraction(str(p)) for _, p in pesos)
        if suma != 100:
            raise _criterio_invalido("Los porcentajes deben sumar 100")
        return repartir_proporcional(total, pesos)


def crear_criterio(tipo: str, params: dict[str, float] | None = None) -> CriterioDivision:
    """Factory: recibe tipo y valores; el repositorio reconstruye estos desde filas."""
    p = params or {}
    match tipo:
        case "IGUALITARIA":
            if p:
                raise _criterio_invalido("La división igualitaria no necesita parámetros")
            return DivisionIgualitaria()
        case "POR_MONTO":
            return DivisionPorMonto(p)
        case "POR_PORCENTAJE":
            return DivisionPorPorcentaje(p)
    raise _criterio_invalido(f"Criterio desconocido: {tipo}")


def calcular_saldos(miembros: list[str], aportes: list[Parte], partes: list[Parte], liquidaciones: list[tuple[str, str, int]]) -> dict[str, int]:
    """/saldo derivado: aportes − partes + pagado − recibido. Saldo > 0: le deben. Invariante F5: suman 0."""
    s = {m: 0 for m in miembros}
    for a in aportes:
        s[a.miembro_id] = s.get(a.miembro_id, 0) + a.monto
    for p in partes:
        s[p.miembro_id] = s.get(p.miembro_id, 0) - p.monto
    for deudor, acreedor, monto in liquidaciones:
        s[deudor] = s.get(deudor, 0) + monto
        s[acreedor] = s.get(acreedor, 0) - monto
    return s


def simplificar_deudas(saldos: dict[str, int]) -> list[tuple[str, str, int]]:
    """Greedy: empareja al mayor deudor con el mayor acreedor. A lo sumo n − 1 transferencias."""
    deudores = [[m, -s] for m, s in saldos.items() if s < 0]
    acreedores = [[m, s] for m, s in saldos.items() if s > 0]
    orden = lambda x: (-x[1], x[0])  # noqa: E731
    out: list[tuple[str, str, int]] = []
    while deudores and acreedores:
        deudores.sort(key=orden)
        acreedores.sort(key=orden)
        d, a = deudores[0], acreedores[0]
        monto = min(d[1], a[1])
        out.append((d[0], a[0], monto))
        d[1] -= monto
        a[1] -= monto
        if d[1] == 0:
            deudores.pop(0)
        if a[1] == 0:
            acreedores.pop(0)
    return out


def balance_entre(miembro_id: str, deudas: list[tuple[str, str, int]]) -> list[tuple[str, int]]:
    out: dict[str, int] = {}
    for deudor, acreedor, monto in deudas:
        if deudor == miembro_id:
            out[acreedor] = out.get(acreedor, 0) - monto
        if acreedor == miembro_id:
            out[deudor] = out.get(deudor, 0) + monto
    return list(out.items())


def simplificar_deudas_optimas(saldos: dict[str, int]) -> list[tuple[str, str, int]]:
    """Mínimo exacto: n menos la máxima cantidad de subconjuntos disjuntos de suma cero.

    DP sobre subconjuntos, O(n·2**n) tiempo y O(2**n) memoria. Limitada a 20 saldos
    no nulos; usa enteros Python para no desbordar al sumar montos de PostgreSQL.
    No modifica saldos ni registra pagos. Ver ADR 0010 para la justificación.
    """
    if sum(saldos.values()) != 0:
        raise invalido("FINANZAS_SALDOS_INVALIDOS", "Los saldos deben sumar cero")
    items = sorted((m, s) for m, s in saldos.items() if s)
    n = len(items)
    if n > 20:
        raise invalido("FINANZAS_SIMPLIFICACION_LIMITE", "El cálculo exacto admite hasta 20 personas con saldo pendiente")
    if not n:
        return []
    cantidad = 1 << n
    sumas = [0] * cantidad
    grupos = bytearray(cantidad)
    for mascara in range(1, cantidad):
        bit = mascara & -mascara
        sumas[mascara] = sumas[mascara ^ bit] + items[bit.bit_length() - 1][1]
        restantes, mejor = mascara, 0
        while restantes:
            bit = restantes & -restantes
            anterior = grupos[mascara ^ bit]
            if anterior > mejor:
                mejor = anterior
            restantes ^= bit
        grupos[mascara] = mejor + (sumas[mascara] == 0)

    # Reconstruir la partición óptima. Dentro de cada grupo, greedy salda en k−1 pagos.
    mascara, grupo = cantidad - 1, {}
    pagos = []
    while mascara:
        objetivo = grupos[mascara] - (sumas[mascara] == 0)
        restantes = mascara
        while restantes:
            bit = restantes & -restantes
            if grupos[mascara ^ bit] == objetivo:
                break
            restantes ^= bit
        mid, saldo = items[bit.bit_length() - 1]
        grupo[mid] = saldo
        mascara ^= bit
        if sumas[mascara] == 0:
            pagos.extend(simplificar_deudas(grupo))
            grupo = {}
    return pagos
