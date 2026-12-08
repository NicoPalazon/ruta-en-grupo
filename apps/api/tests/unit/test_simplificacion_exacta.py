import random
from functools import lru_cache

import pytest

from viajes.modules.finanzas.domain.dinero import simplificar_deudas, simplificar_deudas_optimas
from viajes.shared.domain.errores import DomainError


@lru_cache(None)
def minimo_por_busqueda(valores: tuple[int, ...]) -> int:
    """Oráculo independiente por liquidación recursiva, solo para grupos pequeños."""
    valores = tuple(v for v in valores if v)
    if not valores:
        return 0
    primero, *resto = valores
    mejor = len(valores) - 1
    for i, otro in enumerate(resto):
        if primero * otro < 0:
            siguientes = resto.copy()
            siguientes[i] += primero
            mejor = min(mejor, 1 + minimo_por_busqueda(tuple(sorted(siguientes))))
    return mejor


def test_greedy_no_es_minimo_y_el_calculo_exacto_si():
    saldos = dict(zip("abcde", [-8, -5, -5, 10, 8], strict=True))
    assert len(simplificar_deudas(saldos)) == 4
    assert len(simplificar_deudas_optimas(saldos)) == 3
    assert saldos == dict(zip("abcde", [-8, -5, -5, 10, 8], strict=True))


def test_plan_optimo_conserva_saldos_y_coincide_con_oraculo_independiente():
    rng = random.Random(20261114)
    for n in range(2, 8):
        for _ in range(40):
            valores = [rng.randint(-10, 10) for _ in range(n - 1)]
            valores.append(-sum(valores))
            saldos = {str(i): v for i, v in enumerate(valores)}
            plan = simplificar_deudas_optimas(saldos)
            assert len(plan) == minimo_por_busqueda(tuple(sorted(valores)))
            pendientes = saldos.copy()
            for d, a, monto in plan:
                assert monto > 0 and pendientes[d] < 0 < pendientes[a]
                pendientes[d] += monto
                pendientes[a] -= monto
            assert not any(pendientes.values())
            assert plan == simplificar_deudas_optimas(dict(reversed(list(saldos.items()))))


def test_sin_deudas_montos_grandes_y_limite_del_calculo():
    assert simplificar_deudas_optimas({"a": 0}) == []
    assert simplificar_deudas_optimas({"a": -(10**30), "b": 10**30}) == [("a", "b", 10**30)]
    with pytest.raises(DomainError, match="sumar cero"):
        simplificar_deudas_optimas({"a": 2})
    with pytest.raises(DomainError, match="20 personas"):
        simplificar_deudas_optimas({**{str(i): 1 for i in range(20)}, "deudor": -20})
