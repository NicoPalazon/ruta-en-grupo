"""Modelos de respuesta (`response_model`) del módulo Decisiones (ADR 0018).

Los servicios devuelven dicts; FastAPI los valida contra estos modelos, descarta lo no
declarado y los publica en OpenAPI, de donde salen los tipos del front (`pnpm api:generar`).
Los Literal se toman del dominio: si cambia un estado, cambia también el contrato.
"""

from __future__ import annotations

from typing import Literal

from ....shared.interface.http import Salida
from ....shared.interface.ubicacion import UbicacionSalida
from ..domain.encuesta import EstadoEncuesta
from ..domain.propuesta import EstadoPropuesta, TipoPropuesta

Dato = str | int | float | bool | None


class PropuestaSalida(Salida):
    id: str
    tipo: TipoPropuesta
    titulo: str
    descripcion: str | None
    resumen: str
    enlace_referencia: str | None
    costo_estimado: int | None
    ubicacion_id: str | None
    ubicacion: UbicacionSalida | None
    datos: dict[str, Dato]
    estado: EstadoPropuesta
    autor_miembro_id: str
    fecha_creacion: str


class OpcionEncuestaSalida(Salida):
    id: str
    propuesta_id: str
    titulo: str
    efecto: Literal["APROBAR", "RECHAZAR"]
    tipo: TipoPropuesta | None
    votos: int


class EncuestaSalida(Salida):
    id: str
    pregunta: str
    estado: EstadoEncuesta
    fecha_cierre: str | None
    total_votos: int
    modo_respuesta: Literal["UNICA", "MULTIPLE"]
    resultado_aplicado: bool
    mis_votos: list[str]
    mi_voto: str | None
    opcion_ganadora_id: str | None
    propuesta_ganadora_id: str | None
    opciones_empatadas: list[str]
    decision_id: str | None
    creada_por_miembro_id: str
    creada_en: str
    opciones: list[OpcionEncuestaSalida]


class PropuestaDeDecision(Salida):
    id: str
    tipo: TipoPropuesta
    titulo: str
    resumen: str
    ubicacion_id: str | None
    ubicacion: UbicacionSalida | None


class DecisionSalida(Salida):
    id: str
    asunto: str
    observacion: str | None
    estado: Literal["CONFIRMADA", "REABIERTA", "ANULADA"]
    fecha_tomada: str
    encuesta_id: str | None
    propuesta: PropuestaDeDecision | None


class ComentarioSalida(Salida):
    id: str
    autor_miembro_id: str
    texto: str
    fecha_hora: str
    editado_en: str | None
