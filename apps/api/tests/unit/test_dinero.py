"""Dinero, criterios de división, saldos y deudas (portado de packages/domain-money)."""

import random

import pytest

from viajes.modules.finanzas.domain.dinero import (
    DivisionIgualitaria,
    DivisionPorMonto,
    DivisionPorPorcentaje,
    Parte,
    calcular_saldos,
    crear_criterio,
    simplificar_deudas,
)
from viajes.shared.domain.errores import DomainError

total = lambda ps: sum(p.monto for p in ps)  # noqa: E731


def test_igualitaria_reparte_centavos_deterministicamente():
    assert DivisionIgualitaria().distribuir(10000, ["c", "a", "b"]) == [Parte("a", 3334), Parte("b", 3333), Parte("c", 3333)]


def test_ejemplo_del_tp_cena_de_100_mil_entre_5():
    assert all(p.monto == 2_000_000 for p in DivisionIgualitaria().distribuir(10_000_000, list("12345")))


def test_igualitaria_rechaza_sin_participantes_o_repetidos():
    for ps in ([], ["a", "a"]):
        with pytest.raises(DomainError):
            DivisionIgualitaria().distribuir(100, ps)


def test_propiedad_suma_de_partes_es_el_total_F2():
    for _ in range(500):
        monto, n = random.randint(1, 10_000_000), random.randint(1, 20)
        assert total(DivisionIgualitaria().distribuir(monto, [f"m{k}" for k in range(n)])) == monto


def test_por_monto_valida_suma():
    assert total(DivisionPorMonto({"a": 700, "b": 300}).distribuir(1000, ["a", "b"])) == 1000
    with pytest.raises(DomainError) as e:
        DivisionPorMonto({"a": 700, "b": 200}).distribuir(1000, ["a", "b"])
    assert e.value.code == "FINANZAS_CRITERIO_INVALIDO"


def test_por_porcentaje_mayor_resto_y_suma_100():
    assert total(DivisionPorPorcentaje({"a": 33.33, "b": 33.33, "c": 33.34}).distribuir(100, ["a", "b", "c"])) == 100
    with pytest.raises(DomainError):
        DivisionPorPorcentaje({"a": 50, "b": 40}).distribuir(100, ["a", "b"])
    for _ in range(300):
        monto, a = random.randint(1, 1_000_000), random.randint(0, 100)
        assert total(DivisionPorPorcentaje({"a": a, "b": 100 - a}).distribuir(monto, ["a", "b"])) == monto


def test_factory_reconstruye_desde_lo_persistido():
    c = crear_criterio("POR_PORCENTAJE", {"a": 25, "b": 75})
    assert c.tipo == "POR_PORCENTAJE" and c.params() == {"a": 25, "b": 75}


@pytest.mark.parametrize('tipo,params', [
    ('IGUALITARIA', {'a': 1}),
    ('POR_PORCENTAJE', {'a': 100, 'extra': 0}),
    ('POR_MONTO', {'a': float('inf')}),
    ('POR_MONTO', {'a': float('nan')}),
    ('POR_MONTO', {'a': 1e308}),
])
def test_parametros_exactos_y_finitos(tipo, params):
    with pytest.raises(DomainError) as error:
        crear_criterio(tipo, params).distribuir(100, ['a'])
    assert error.value.code == 'FINANZAS_CRITERIO_INVALIDO'


def test_suma_de_porcentajes_fuera_de_rango_devuelve_error_de_dominio():
    with pytest.raises(DomainError):
        DivisionPorPorcentaje({'a': 1e308, 'b': 1e308}).distribuir(100, ['a', 'b'])


def test_saldos_ejemplo_del_tp_2_aportes_5_partes():
    ms = list("abcde")
    aportes = [Parte("a", 60_000), Parte("b", 40_000)]
    partes = DivisionIgualitaria().distribuir(100_000, ms)
    s = calcular_saldos(ms, aportes, partes, [])
    assert s == {"a": 40_000, "b": 20_000, "c": -20_000, "d": -20_000, "e": -20_000}
    deudas = simplificar_deudas(s)
    assert len(deudas) <= 4
    assert all(v == 0 for v in calcular_saldos(ms, aportes, partes, deudas).values())


def test_propiedad_saldos_suman_cero_y_simplificar_salda_todo_F5():
    for _ in range(200):
        ms = [f"m{k}" for k in range(random.randint(2, 20))]
        aportes, partes = [], []
        for _ in range(5):
            monto = random.randint(1, 100_000)
            aportes.append(Parte(random.choice(ms), monto))
            partes += DivisionIgualitaria().distribuir(monto, ms)
        s = calcular_saldos(ms, aportes, partes, [])
        assert sum(s.values()) == 0
        deudas = simplificar_deudas(s)
        assert len(deudas) <= len(ms) - 1
        assert all(v == 0 for v in calcular_saldos(ms, aportes, partes, deudas).values())
