from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AnyHttpUrl, Field, model_validator

from ....shared.interface.http import Entrada
from ....shared.interface.ubicacion import UbicacionIn
from ...nucleo.http_api import miembro_actual, organizador_actual
from ...nucleo.public_api import MiembroContexto
from ..application.servicio import DecisionesService
from .deps import decisiones_service
from .esquemas import ComentarioSalida, DecisionSalida, EncuestaSalida, PropuestaSalida

router = APIRouter(prefix="/viajes/{viajeId}", tags=["decisiones"])
Svc = DecisionesService



Dato = str | int | float | bool | None


class CrearPropuesta(Entrada):
    tipo: Literal["DESTINO", "ALOJAMIENTO", "ACTIVIDAD", "TRANSPORTE", "FECHAS"]
    titulo: str = Field(min_length=1, max_length=200)
    descripcion: str | None = Field(default=None, max_length=4000)
    enlace_referencia: AnyHttpUrl | None = None
    costo_estimado: int | None = Field(default=None, ge=0)
    ubicacion: UbicacionIn | None = None
    datos: dict[str, Dato] = Field(default_factory=dict)


class EditarPropuesta(Entrada):
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    descripcion: str | None = Field(default=None, max_length=4000)
    enlace_referencia: AnyHttpUrl | None = None
    costo_estimado: int | None = Field(default=None, ge=0)
    ubicacion: UbicacionIn | None = None
    datos: dict[str, Dato] | None = None


class CrearEncuesta(Entrada):
    modo_respuesta: Literal["UNICA", "MULTIPLE"] = "UNICA"
    pregunta: str = Field(min_length=1, max_length=300)
    propuesta_ids: list[str] = Field(min_length=1)
    fecha_cierre: datetime | None = None


class OpcionIn(Entrada):
    opcion_id: str


class VotoIn(Entrada):
    opcion_ids: list[str] | None = Field(default=None, min_length=1, max_length=100)
    opcion_id: str | None = None  # Compatibilidad con clientes de respuesta única.

    @model_validator(mode="after")
    def respuesta(self):
        if (self.opcion_ids is None) == (self.opcion_id is None):
            raise ValueError("Indicá opcionIds o opcionId")
        return self


class ConfirmarDecision(Entrada):
    propuesta_id: str
    encuesta_id: str | None = None
    asunto: str | None = Field(default=None, max_length=300)
    observacion: str | None = Field(default=None, max_length=2000)


class ComentarioIn(Entrada):
    objetivo_tipo: Literal["PROPUESTA", "ACTIVIDAD", "GASTO"]
    objetivo_id: str
    texto: str = Field(min_length=1, max_length=2000)


class TextoIn(Entrada):
    texto: str = Field(min_length=1, max_length=2000)


def _sin_204() -> Response:
    return Response(status_code=204)


@router.get("/propuestas", response_model=list[PropuestaSalida], summary="Propuestas del viaje")
async def propuestas(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.listar_propuestas(m.viaje_id)


@router.post("/propuestas", status_code=201, response_model=PropuestaSalida, summary="Proponer (CU1)")
async def crear_propuesta(b: CrearPropuesta, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.crear_propuesta(m, b.tipo, b.titulo, b.descripcion, str(b.enlace_referencia) if b.enlace_referencia else None,
                                   b.costo_estimado, b.ubicacion.model_dump() if b.ubicacion else None, b.datos)


@router.patch("/propuestas/{id}", response_model=PropuestaSalida, summary="Editar una propuesta")
async def editar_propuesta(id: str, b: EditarPropuesta, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    cambios = b.model_dump(exclude_unset=True)
    if "enlace_referencia" in cambios and cambios["enlace_referencia"] is not None:
        cambios["enlace_referencia"] = str(cambios["enlace_referencia"])
    return await s.editar_propuesta(m, id, cambios)


@router.post("/propuestas/{id}/descartar", status_code=204)
async def descartar(id: str, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    await s.descartar_propuesta(m, id)
    return _sin_204()


@router.get("/encuestas", response_model=list[EncuestaSalida], summary="Votaciones del viaje")
async def encuestas(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.listar_encuestas(m)


@router.get("/encuestas/{id}", response_model=EncuestaSalida, summary="Detalle de una votación")
async def encuesta(id: str, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.detalle_encuesta(m, id)


@router.post("/encuestas", status_code=201, response_model=EncuestaSalida, summary="Abrir votación Sí / No o entre alternativas")
async def abrir(b: CrearEncuesta, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(decisiones_service)):
    return await s.abrir_encuesta(m, b.pregunta, b.propuesta_ids, b.fecha_cierre, b.modo_respuesta)


@router.put("/encuestas/{id}/voto", response_model=EncuestaSalida, summary="Votar o cambiar el voto")
async def votar(id: str, b: VotoIn, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.votar(m, id, b.opcion_ids if b.opcion_ids is not None else [b.opcion_id])


@router.delete("/encuestas/{id}/voto", status_code=204)
async def retirar_voto(id: str, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    await s.retirar_voto(m, id)
    return _sin_204()


@router.post("/encuestas/{id}/cerrar", response_model=EncuestaSalida, summary="Cerrar la votación")
async def cerrar(id: str, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(decisiones_service)):
    return await s.cerrar_encuesta(m, id)


@router.post("/encuestas/{id}/desempatar", response_model=EncuestaSalida, summary="«extend» Resolviendo un empate")
async def desempatar(id: str, b: OpcionIn, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(decisiones_service)):
    return await s.desempatar(m, id, b.opcion_id)


@router.post("/encuestas/{id}/reabrir", response_model=EncuestaSalida, summary="Reabrir la votación")
async def reabrir_encuesta(id: str, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(decisiones_service)):
    return await s.reabrir_encuesta(m, id)


@router.get("/decisiones", response_model=list[DecisionSalida], summary="Decisiones del viaje")
async def decisiones(m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.listar_decisiones(m.viaje_id)


@router.post("/decisiones", status_code=201, response_model=DecisionSalida, summary="Confirmar una decisión")
async def confirmar(b: ConfirmarDecision, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(decisiones_service)):
    return await s.confirmar_decision(m, b.propuesta_id, b.encuesta_id, b.asunto, b.observacion)


@router.post("/decisiones/{id}/reabrir", status_code=204)
async def reabrir_decision(id: str, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(decisiones_service)):
    await s.reabrir_decision(m, id)
    return _sin_204()


@router.post("/decisiones/{id}/anular", status_code=204)
async def anular(id: str, m: MiembroContexto = Depends(organizador_actual), s: Svc = Depends(decisiones_service)):
    await s.anular_decision(m, id)
    return _sin_204()


@router.get("/comentarios", response_model=list[ComentarioSalida], summary="Comentarios de una propuesta, actividad o gasto")
async def comentarios(objetivoTipo: Literal["PROPUESTA", "ACTIVIDAD", "GASTO"] = Query(), objetivoId: str = Query(),
                      m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.listar_comentarios(m.viaje_id, objetivoTipo, objetivoId)


@router.post("/comentarios", status_code=201, response_model=ComentarioSalida, summary="Comentar")
async def comentar(b: ComentarioIn, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.comentar(m, b.objetivo_tipo, b.objetivo_id, b.texto)


@router.patch("/comentarios/{id}", response_model=ComentarioSalida, summary="Editar mi comentario")
async def editar_comentario(id: str, b: TextoIn, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    return await s.editar_comentario(m, id, b.texto)


@router.delete("/comentarios/{id}", status_code=204)
async def eliminar_comentario(id: str, m: MiembroContexto = Depends(miembro_actual), s: Svc = Depends(decisiones_service)):
    await s.eliminar_comentario(m, id)
    return _sin_204()
