"""Invariantes de negocio de cada módulo (CONTEXT.md §6)."""

from datetime import UTC, datetime, timedelta

import pytest

from viajes.modules.decisiones.domain.decision import Decision
from viajes.modules.decisiones.domain.encuesta import Encuesta
from viajes.modules.decisiones.domain.propuesta import crear_propuesta
from viajes.modules.finanzas.domain.dinero import DivisionIgualitaria
from viajes.modules.finanzas.domain.gasto import Gasto
from viajes.modules.nucleo.domain.viaje import Viaje
from viajes.modules.planificacion.domain.itinerario import Itinerario
from viajes.modules.tiempo_real.domain.posicion import PosicionCompartida
from viajes.shared.domain.errores import DomainError
from viajes.shared.domain.ubicacion import Ubicacion

AHORA = datetime(2027, 1, 1, 12, tzinfo=UTC)


def codigo(fn):
    with pytest.raises(DomainError) as e:
        fn()
    return e.value.code


def viaje():
    return Viaje.crear("V", "ARS", "UTC", "u1", AHORA)


# ---------- Núcleo ----------

def test_N1_quien_crea_es_organizador_y_no_puede_irse_si_es_el_unico():
    v = viaje()
    assert v.miembros[0].rol == "ORGANIZADOR"
    v.agregar_miembro("u2", 20, AHORA)
    assert codigo(lambda: v.abandonar("u1", 0)) == "NUCLEO_ULTIMO_ORGANIZADOR"
    v.promover_a_organizador(v.miembro_de("u2").id)
    v.abandonar("u1", 0)
    assert len(v.miembros_activos) == 1


def test_N2_N3_un_miembro_por_usuario_y_tope():
    v = viaje()
    assert codigo(lambda: v.agregar_miembro("u1", 20, AHORA)) == "NUCLEO_YA_ES_MIEMBRO"
    v.agregar_miembro("u2", 2, AHORA)
    assert codigo(lambda: v.agregar_miembro("u3", 2, AHORA)) == "NUCLEO_VIAJE_COMPLETO"


def test_N5_periodo_valido():
    assert codigo(lambda: viaje().definir_periodo("2027-02-01", "2027-01-01")) == "NUCLEO_PERIODO_INVALIDO"



# ---------- Decisiones ----------

def prop(titulo):
    return crear_propuesta("DESTINO", AHORA, viaje_id="v", autor_miembro_id="m1", titulo=titulo, descripcion=None,
                           enlace_referencia=None, costo_estimado=None, ubicacion_id=None, datos={})


def test_D1_dos_o_mas_opciones():
    assert codigo(lambda: Encuesta.abrir("v", "?", ["a", "a"], None, "m", AHORA)) == "DECISIONES_OPCIONES_INVALIDAS"


def test_D2_D3_D5_voto_unico_empate_y_desempate():
    e = Encuesta.abrir("v", "?", ["a", "b"], None, "m", AHORA)
    o1, o2 = e.opciones
    e.votar("m1", o1.id, AHORA)
    e.votar("m1", o2.id, AHORA)  # reemplaza
    e.votar("m2", o1.id, AHORA)
    assert [c["votos"] for c in e.conteo()] == [1, 1]
    e.cerrar(AHORA)
    assert e.estado == "EMPATADA"
    assert codigo(lambda: e.votar("m3", o1.id, AHORA)) == "DECISIONES_ENCUESTA_CERRADA"
    e.desempatar(o2.id)
    assert e.propuesta_ganadora_id() == "b"


def test_cierre_automatico_por_fecha():
    e = Encuesta.abrir("v", "?", ["a", "b"], AHORA + timedelta(seconds=1), "m", AHORA)
    despues = AHORA + timedelta(seconds=2)
    assert e.debe_cerrarse(despues)
    assert codigo(lambda: e.votar("m", e.opciones[0].id, despues)) == "DECISIONES_ENCUESTA_CERRADA"


def test_D4_resultado_propio_y_decision_sin_mutar_otros_agregados():
    a, b = prop("A"), prop("B")
    e = Encuesta.abrir("v", "?", [a.id, b.id], None, "m", AHORA)
    e.votar("m1", e.opciones[0].id, AHORA)
    e.cerrar(AHORA)
    assert e.resultado_por_aplicar().propuesta_id == a.id
    d = Decision.confirmar("v", e.id, a.id, e.pregunta, "m", AHORA)
    assert a.estado == "ABIERTA"  # El caso de uso coordina; Decision no modifica Propuesta.
    e.marcar_resultado_aplicado()
    assert e.resultado_por_aplicar() is None
    d.reabrir()
    assert (d.estado, e.estado) == ("REABIERTA", "CERRADA")
    assert codigo(d.reabrir) == "DECISIONES_DECISION_NO_VIGENTE"
    e.reabrir()
    assert (e.estado, e.resultado_aplicado, len(e.votos)) == ("ABIERTA", False, 1)


def test_resultado_no_explica_efecto_y_aplicacion_sin_pesos():
    e = Encuesta.abrir("v", "?", ["a"], None, "m", AHORA)
    assert {o.efecto for o in e.opciones} == {"APROBAR", "RECHAZAR"}
    assert all(not hasattr(o, "posicion") for o in e.opciones)
    assert codigo(e.marcar_resultado_aplicado) == "DECISIONES_ENCUESTA_ABIERTA"
    e.votar("m", e.opciones[1].id, AHORA)
    e.cerrar(AHORA)
    assert e.propuesta_ganadora_id() is None
    assert e.resultado_por_aplicar().efecto == "RECHAZAR"
    assert [c["votos"] for c in e.conteo()] == [0, 1]
    e.marcar_resultado_aplicado()
    assert e.resultado_por_aplicar() is None
    e.opcion_ganadora_id, e.resultado_aplicado = "ajena", False
    assert codigo(e.resultado_por_aplicar) == "DECISIONES_RESULTADO_INVALIDO"


def test_polimorfismo_y_validacion_por_subtipo():
    base = dict(viaje_id="v", autor_miembro_id="m", descripcion=None, enlace_referencia=None, costo_estimado=None, ubicacion_id=None)
    f = crear_propuesta("FECHAS", AHORA, titulo="F", datos={"desde": "2027-01-01", "hasta": "2027-01-07"}, **base)
    assert "7 días" in f.obtener_descripcion()
    assert codigo(lambda: crear_propuesta("FECHAS", AHORA, titulo="F", datos={"desde": "2027-01-07", "hasta": "2027-01-01"}, **base)) == "DECISIONES_DATOS_INVALIDOS"
    Ubicacion.crear("x", 0, 0)
    assert codigo(lambda: crear_propuesta("TRANSPORTE", AHORA, titulo="T", datos={}, **{**base, "ubicacion_id": "lugar"})) == "DECISIONES_UBICACION_NO_ADMITIDA"


# ---------- Planificación ----------

def itinerario():
    return Itinerario("v", [], "2027-01-10", "2027-01-12")


def test_P1_dia_fuera_del_periodo():
    assert codigo(lambda: itinerario().programar("2027-01-20", "x", "10:00", 60)) == "PLANIFICACION_DIA_FUERA_DEL_VIAJE"


def test_P2_superposicion_es_advertencia_y_ordena_por_horario():
    it = itinerario()
    it.programar("2027-01-10", "B", "12:00", 60)
    _, adv = it.programar("2027-01-10", "A", "11:30", 60)
    assert len(adv) == 1
    assert [a.titulo for a in it.obtener_agenda("2027-01-10")] == ["A", "B"]


def test_P3_una_decision_una_actividad():
    it = itinerario()
    it.programar("2027-01-10", "x", "10:00", 60, decision_id="d1")
    assert codigo(lambda: it.programar("2027-01-11", "x", "10:00", 60, decision_id="d1")) == "PLANIFICACION_DECISION_YA_PLANIFICADA"


# ---------- Finanzas ----------

CTX = dict(miembros_del_viaje={"a", "b", "c"}, moneda_base="ARS")
DATOS = dict(concepto="Cena", fecha="2027-01-10", monto_total=1000, moneda="ARS", categoria="COMIDA", participantes=["a", "b", "c"], criterio=DivisionIgualitaria())


def test_F1_F2_suman_el_total_y_aportes_se_consolidan():
    g = Gasto.registrar("v", "a", AHORA, **CTX, **{**DATOS, "aportes": [("a", 400), ("a", 600)]})
    assert len(g.aportes) == 1
    assert [p.monto_asignado for p in g.partes] == [334, 333, 333]
    assert g.validar_distribucion()


def test_repartir_un_centavo_conserva_todos_los_participantes():
    g = Gasto.registrar('v', 'a', AHORA, **CTX,
        **{**DATOS, 'monto_total': 1, 'aportes': [('a', 1)]})
    assert len(g.partes) == 3
    assert sorted(p.monto_asignado for p in g.partes) == [0, 0, 1]
    assert g.validar_distribucion()


def test_F3_F4_y_moneda_base():
    reg = lambda **d: Gasto.registrar("v", "a", AHORA, **CTX, **{**DATOS, **d})  # noqa: E731
    assert codigo(lambda: reg(aportes=[("a", 999)])) == "FINANZAS_DISTRIBUCION_INVALIDA"
    assert codigo(lambda: reg(aportes=[("z", 1000)])) == "FINANZAS_MIEMBRO_AJENO"
    assert codigo(lambda: reg(moneda="USD", aportes=[("a", 1000)])) == "FINANZAS_MONEDA_DISTINTA"


# ---------- Tiempo real ----------

def test_T3_vigencia_de_la_posicion():
    p = PosicionCompartida("viaje", "m", "u", -41, -71, 10, AHORA, AHORA, 1, 2, 3)
    assert p.esta_vigente(AHORA + timedelta(seconds=60))
    assert not p.esta_vigente(AHORA + timedelta(seconds=180))


def test_ubicacion_distancia_haversine():
    obelisco = Ubicacion.crear("Obelisco", -34.6037, -58.3816)
    congreso = Ubicacion.crear("Congreso", -34.6097, -58.3925)
    assert obelisco.distancia_a(congreso) > 1100
    assert obelisco.es_cercana_a(congreso, 1500)


@pytest.mark.parametrize("saldo", [-100, 100])
def test_abandonar_exige_saldo_personal_cero_sin_cambiar_membresia(saldo):
    v = viaje()
    integrante = v.agregar_miembro("u2", 20, AHORA)
    integrante.activar_ubicacion()
    assert codigo(lambda: v.abandonar("u2", saldo)) == "NUCLEO_SALDO_PENDIENTE"
    assert integrante.activo and integrante.compartiendo_ubicacion
    v.abandonar("u2", 0)
    assert not integrante.activo and not integrante.compartiendo_ubicacion


def test_opciones_de_encuesta_en_orden_estable():
    # Antes el orden dependía de UUID v7 del mismo milisegundo: «No» salía primero al azar.
    for _ in range(50):
        si_no = Encuesta.abrir("v", "¿Vamos?", ["p1"], None, "m", AHORA).opciones_ordenadas()
        assert [o.texto for o in si_no] == ["Sí", "No"]
        alternativas = Encuesta.abrir("v", "¿Cuál?", ["p2", "p1", "p3"], None, "m", AHORA).opciones_ordenadas()
        assert [o.propuesta_id for o in alternativas] == ["p1", "p2", "p3"]
