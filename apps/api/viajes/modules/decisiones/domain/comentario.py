"""Comentario contextual: vive en una propuesta, actividad o gasto (no hay chat general)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ....shared.domain.errores import invalido, prohibido
from ....shared.domain.ids import uuid7

ObjetivoComentario = Literal["PROPUESTA", "ACTIVIDAD", "GASTO"]


@dataclass
class Comentario:
    id: str
    viaje_id: str
    objetivo_tipo: ObjetivoComentario
    objetivo_id: str
    autor_miembro_id: str
    texto: str
    fecha_hora: datetime
    editado_en: datetime | None = None
    eliminado: bool = False

    @staticmethod
    def escribir(viaje_id: str, objetivo_tipo: ObjetivoComentario, objetivo_id: str, autor: str, texto: str, ahora: datetime) -> Comentario:
        if not texto.strip():
            raise invalido("DECISIONES_COMENTARIO_VACIO", "El comentario está vacío")
        return Comentario(uuid7(), viaje_id, objetivo_tipo, objetivo_id, autor, texto.strip(), ahora)

    def editar(self, por: str, texto: str, ahora: datetime) -> None:
        if por != self.autor_miembro_id:
            raise prohibido("DECISIONES_SOLO_AUTOR", "Solo el autor puede editar el comentario")
        if not texto.strip():
            raise invalido("DECISIONES_COMENTARIO_VACIO", "El comentario está vacío")
        self.texto, self.editado_en = texto.strip(), ahora

    def eliminar(self, por: str, es_organizador: bool) -> None:
        if por != self.autor_miembro_id and not es_organizador:
            raise prohibido("DECISIONES_SOLO_AUTOR", "Solo el autor o el organizador pueden eliminarlo")
        self.eliminado = True

    def to_dict(self) -> dict:
        return {"id": self.id, "autorMiembroId": self.autor_miembro_id, "texto": self.texto,
                "fechaHora": self.fecha_hora.isoformat(), "editadoEn": self.editado_en.isoformat() if self.editado_en else None}
