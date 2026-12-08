"""Encuesta (proceso de decidir), separada de Decision (resultado).

D1: Sí/No o alternativas · D2: una o varias respuestas por miembro, modificables hasta el cierre · D3: cerrada no acepta votos ·
D5: empate → EMPATADA hasta que el organizador desempata («extend» del CU1).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ....shared.domain.errores import conflicto, invalido, no_encontrado
from ....shared.domain.ids import uuid7

EstadoEncuesta = Literal["ABIERTA", "EMPATADA", "CERRADA"]


@dataclass
class OpcionEncuesta:
    id: str
    propuesta_id: str
    texto: str | None = None
    efecto: Literal["APROBAR", "RECHAZAR"] = "APROBAR"


@dataclass
class Voto:
    id: str
    opcion_id: str
    miembro_id: str
    fecha_hora: datetime


@dataclass
class Encuesta:
    id: str
    viaje_id: str
    pregunta: str
    fecha_cierre: datetime | None
    estado: EstadoEncuesta
    opciones: list[OpcionEncuesta]
    votos: list[Voto]
    opcion_ganadora_id: str | None
    creada_por_miembro_id: str
    creada_en: datetime
    cerrada_en: datetime | None = None
    modo_respuesta: Literal["UNICA", "MULTIPLE"] = "UNICA"
    resultado_aplicado: bool = False

    @staticmethod
    def abrir(viaje_id: str, pregunta: str, propuesta_ids: list[str], fecha_cierre: datetime | None, creada_por: str, ahora: datetime,
              modo_respuesta: Literal["UNICA", "MULTIPLE"] = "UNICA") -> Encuesta:
        ids = list(dict.fromkeys(propuesta_ids))
        if not ids or len(ids) != len(propuesta_ids):
            raise invalido("DECISIONES_OPCIONES_INVALIDAS", "Elegí al menos una propuesta, sin repetirla")
        if modo_respuesta not in ("UNICA", "MULTIPLE") or (len(ids) == 1 and modo_respuesta != "UNICA"):
            raise invalido("DECISIONES_MODO_INVALIDO", "Sí / No admite una única respuesta por persona")
        if not pregunta.strip():
            raise invalido("DECISIONES_PREGUNTA_REQUERIDA", "La votación necesita una pregunta")
        if fecha_cierre and fecha_cierre <= ahora:
            raise invalido("DECISIONES_CIERRE_PASADO", "La fecha de cierre ya pasó")
        opciones = ([OpcionEncuesta(uuid7(), ids[0], "Sí"), OpcionEncuesta(uuid7(), ids[0], "No", "RECHAZAR")]
                    if len(ids) == 1 else [OpcionEncuesta(uuid7(), pid) for pid in ids])
        return Encuesta(uuid7(), viaje_id, pregunta.strip(), fecha_cierre, "ABIERTA", opciones, [], None,
                        creada_por, ahora, modo_respuesta=modo_respuesta)

    def opciones_ordenadas(self) -> list[OpcionEncuesta]:
        """Orden estable para mostrar: «Sí» antes que «No»; entre alternativas, por propuesta.

        Los ids son UUID v7 generados en el mismo milisegundo, así que ordenar solo por id daba un
        orden aleatorio (a veces «No» primero). La propuesta_id de cada alternativa es anterior y
        distinta, por eso sí sirve como criterio estable.
        """
        return sorted(self.opciones, key=lambda o: (o.efecto == "RECHAZAR", o.propuesta_id, o.id))

    def debe_cerrarse(self, ahora: datetime) -> bool:
        return self.estado == "ABIERTA" and self.fecha_cierre is not None and ahora >= self.fecha_cierre

    def votar(self, miembro_id: str, opcion_id: str, ahora: datetime) -> Voto:
        return self.votar_opciones(miembro_id, [opcion_id], ahora)[0]

    def votar_opciones(self, miembro_id: str, opcion_ids: list[str], ahora: datetime) -> list[Voto]:
        if self.estado != "ABIERTA" or self.debe_cerrarse(ahora):
            raise conflicto("DECISIONES_ENCUESTA_CERRADA", "La votación ya cerró")  # D3
        if not opcion_ids or len(set(opcion_ids)) != len(opcion_ids) or (self.modo_respuesta == "UNICA" and len(opcion_ids) != 1):
            raise invalido("DECISIONES_RESPUESTA_INVALIDA", "Elegí una opción, o varias si la votación lo permite, sin repetirlas")
        if not set(opcion_ids).issubset({o.id for o in self.opciones}):
            raise no_encontrado("DECISIONES_OPCION_INEXISTENTE", "Opción inexistente")
        anteriores = {v.opcion_id: v for v in self.votos if v.miembro_id == miembro_id}
        nuevos = [Voto(anteriores[oid].id if oid in anteriores else uuid7(), oid, miembro_id, ahora) for oid in opcion_ids]
        self.votos = [v for v in self.votos if v.miembro_id != miembro_id] + nuevos
        return nuevos

    def retirar_voto(self, miembro_id: str, ahora: datetime) -> None:
        if self.estado != "ABIERTA" or self.debe_cerrarse(ahora):
            raise conflicto("DECISIONES_ENCUESTA_CERRADA", "La votación ya cerró")
        self.votos = [v for v in self.votos if v.miembro_id != miembro_id]

    def conteo(self) -> list[dict]:
        cantidades = Counter(v.opcion_id for v in self.votos)
        return [{"opcionId": o.id, "propuestaId": o.propuesta_id,
                 "votos": cantidades[o.id]} for o in self.opciones]

    def opciones_lideres(self) -> list[str]:
        """Opciones con el máximo de votos (más de una = empate). Sin votos: empatan todas."""
        c = self.conteo()
        mx = max(x["votos"] for x in c)
        return [x["opcionId"] for x in c if x["votos"] == mx]

    def calcular_resultado(self) -> OpcionEncuesta | None:
        lideres = self.opciones_lideres()
        return next(o for o in self.opciones if o.id == lideres[0]) if len(lideres) == 1 else None

    def cerrar(self, ahora: datetime) -> None:
        if self.estado != "ABIERTA":
            raise conflicto("DECISIONES_ENCUESTA_YA_CERRADA", "La votación ya está cerrada")
        ganadora = self.calcular_resultado()
        self.cerrada_en = ahora
        if ganadora:
            self.estado, self.opcion_ganadora_id = "CERRADA", ganadora.id
        else:
            self.estado = "EMPATADA"

    def desempatar(self, opcion_id: str) -> None:
        """«extend» Resolviendo un empate: el organizador elige entre las opciones empatadas."""
        if self.estado != "EMPATADA":
            raise conflicto("DECISIONES_SIN_EMPATE", "La votación no está empatada")
        if opcion_id not in self.opciones_lideres():
            raise invalido("DECISIONES_OPCION_NO_EMPATADA", "Solo se puede elegir entre las opciones empatadas")
        self.estado, self.opcion_ganadora_id = "CERRADA", opcion_id

    def reabrir(self) -> None:
        """Se conservan los votos (historial)."""
        if self.estado != "ABIERTA":
            self.estado, self.opcion_ganadora_id, self.cerrada_en = "ABIERTA", None, None
            self.resultado_aplicado = False
            self.fecha_cierre = None

    def propuesta_ganadora_id(self) -> str | None:
        return next((o.propuesta_id for o in self.opciones if o.id == self.opcion_ganadora_id and o.efecto == "APROBAR"), None)

    def resultado_por_aplicar(self) -> OpcionEncuesta | None:
        if self.estado != "CERRADA" or self.resultado_aplicado:
            return None
        ganadora = next((o for o in self.opciones if o.id == self.opcion_ganadora_id), None)
        if ganadora is None:
            raise conflicto("DECISIONES_RESULTADO_INVALIDO", "La ganadora debe pertenecer a la votación")
        return ganadora

    def marcar_resultado_aplicado(self) -> None:
        if self.estado != "CERRADA":
            raise conflicto("DECISIONES_ENCUESTA_ABIERTA", "La votación aún no tiene un resultado definitivo")
        if not self.resultado_aplicado:
            self.resultado_por_aplicar()
            self.resultado_aplicado = True
