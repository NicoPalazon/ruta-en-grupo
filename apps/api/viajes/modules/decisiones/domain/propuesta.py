"""Propuesta y sus subtipos. El caso de uso la marca DECIDIDA al registrar una aprobación."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, ClassVar, Literal

from ....shared.domain.errores import conflicto, invalido, prohibido
from ....shared.domain.ids import uuid7

TipoPropuesta = Literal["DESTINO", "ALOJAMIENTO", "ACTIVIDAD", "TRANSPORTE", "FECHAS"]
EstadoPropuesta = Literal["ABIERTA", "EN_VOTACION", "DECIDIDA", "DESCARTADA"]
_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _entero(d: dict, k: str) -> None:
    if k in d and d[k] is not None and (not isinstance(d[k], int) or isinstance(d[k], bool) or d[k] < 0):
        raise invalido("DECISIONES_DATOS_INVALIDOS", "Datos del tipo de propuesta inválidos", errores=[{"campo": f"datos.{k}", "mensaje": "Debe ser un entero ≥ 0"}])


def _error_datos(campo: str, mensaje: str):
    return invalido("DECISIONES_DATOS_INVALIDOS", "Datos del tipo de propuesta inválidos", errores=[{"campo": f"datos.{campo}", "mensaje": mensaje}])


@dataclass
class Propuesta(ABC):
    id: str
    viaje_id: str
    autor_miembro_id: str
    titulo: str
    descripcion: str | None
    enlace_referencia: str | None
    costo_estimado: int | None
    ubicacion_id: str | None
    datos: dict[str, Any]
    estado: EstadoPropuesta
    fecha_creacion: datetime
    tipo: ClassVar[TipoPropuesta]
    admite_ubicacion: ClassVar[bool] = False

    @abstractmethod
    def obtener_descripcion(self) -> str:
        """Polimorfismo: cada subtipo describe su alternativa."""

    def validar_datos(self) -> None:  # noqa: B027 — gancho opcional: cada subtipo valida lo propio
        pass

    def validar(self) -> None:
        if not (self.titulo or "").strip():
            raise invalido("DECISIONES_TITULO_REQUERIDO", "La propuesta necesita un título")
        if self.costo_estimado is not None and self.costo_estimado < 0:
            raise invalido("DECISIONES_COSTO_INVALIDO", "El costo estimado debe ser un entero en centavos")
        if self.ubicacion_id and not self.admite_ubicacion:
            raise invalido("DECISIONES_UBICACION_NO_ADMITIDA", f"Una propuesta de {self.tipo.lower()} no se ubica en el mapa")
        self.datos = {k: v for k, v in (self.datos or {}).items() if v is not None}
        self.validar_datos()

    def editar(self, por_miembro_id: str, **cambios: Any) -> None:
        if por_miembro_id != self.autor_miembro_id:
            raise prohibido("DECISIONES_SOLO_AUTOR", "Solo quien creó la propuesta puede editarla")  # D6
        if self.estado in ("DECIDIDA", "DESCARTADA"):
            raise conflicto("DECISIONES_PROPUESTA_CERRADA", "La propuesta ya no se puede editar")
        for k, v in cambios.items():
            setattr(self, k, v)
        self.validar()

    def descartar(self) -> None:
        if self.estado == "DECIDIDA":
            raise conflicto("DECISIONES_PROPUESTA_DECIDIDA", "Primero reabrí la decisión")
        if self.estado == "EN_VOTACION":
            raise conflicto("DECISIONES_PROPUESTA_EN_VOTACION", "La propuesta está en una votación abierta")
        self.estado = "DESCARTADA"

    def marcar_en_votacion(self) -> None:
        if self.estado != "ABIERTA":
            raise conflicto("DECISIONES_PROPUESTA_NO_ABIERTA", f'"{self.titulo}" no está abierta')
        self.estado = "EN_VOTACION"

    def liberar_de_votacion(self) -> None:
        if self.estado == "EN_VOTACION":
            self.estado = "ABIERTA"

    def marcar_decidida(self) -> None:
        if self.estado == "DESCARTADA":
            raise conflicto("DECISIONES_PROPUESTA_DESCARTADA", "La propuesta fue descartada")
        self.estado = "DECIDIDA"

    def reabrir(self) -> None:
        self.estado = "ABIERTA"


class PropuestaLugar(Propuesta, ABC):
    """Abstracta: sus subtipos se ubican en el mapa."""

    admite_ubicacion: ClassVar[bool] = True

    def asociar_ubicacion(self, ubicacion_id: str) -> None:
        self.ubicacion_id = ubicacion_id


class DestinoPropuesto(PropuestaLugar):
    tipo: ClassVar[TipoPropuesta] = "DESTINO"

    def obtener_descripcion(self) -> str:
        return f"Destino: {self.datos.get('nombreDestino') or self.titulo}"


class AlojamientoPropuesto(PropuestaLugar):
    tipo: ClassVar[TipoPropuesta] = "ALOJAMIENTO"

    def validar_datos(self) -> None:
        for k in ("capacidad", "precioTotal", "cantidadNoches"):
            _entero(self.datos, k)

    def calcular_costo_por_persona(self, cant: int) -> int | None:
        total = self.datos.get("precioTotal", self.costo_estimado)
        return None if total is None or cant <= 0 else -(-total // cant)

    def obtener_descripcion(self) -> str:
        n = self.datos.get("cantidadNoches")
        return f"Alojamiento: {self.titulo}" + (f", {n} noches" if n else "")


CATEGORIAS_ACTIVIDAD = {"ACTIVIDAD": "Actividad", "RESTAURANTE": "Restaurante", "PASEO": "Paseo", "MUSEO": "Museo", "NOCTURNA": "Salida nocturna", "OTRO": "Actividad"}


class ActividadPropuesta(PropuestaLugar):
    tipo: ClassVar[TipoPropuesta] = "ACTIVIDAD"

    def validar_datos(self) -> None:
        c = self.datos.get("categoria")
        if c is not None and c not in CATEGORIAS_ACTIVIDAD:
            raise _error_datos("categoria", "Categoría inválida")
        for k in ("duracionEstimadaMin", "costoPorPersona"):
            _entero(self.datos, k)
        fecha, hora = self.datos.get("fecha"), self.datos.get("horaInicio")
        if fecha:
            try:
                date.fromisoformat(fecha)
            except (ValueError, TypeError):
                raise _error_datos("fecha", "Fecha inválida") from None
        if hora and (not isinstance(hora, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hora)):
            raise _error_datos("horaInicio", "Hora inválida (HH:MM)")
        if bool(fecha) != bool(hora):
            raise _error_datos("fecha", "Indicá día y hora juntos, o dejá ambos sin definir")
        dur = self.datos.get("duracionEstimadaMin")
        if dur is not None and not 5 <= dur <= 1440:
            raise _error_datos("duracionEstimadaMin", "La duración debe ser entre 5 y 1440 minutos")
        if fecha and not dur:
            raise _error_datos("duracionEstimadaMin", "Indicá la duración para programar la actividad")

    def estimar_costo_grupo(self, cant: int) -> int | None:
        c = self.datos.get("costoPorPersona")
        return self.costo_estimado if c is None else c * cant

    def obtener_descripcion(self) -> str:
        dur = self.datos.get("duracionEstimadaMin")
        base = f"{CATEGORIAS_ACTIVIDAD.get(self.datos.get('categoria') or '', 'Actividad')}: {self.titulo}"
        return base + (f", {round(dur / 60, 1):g} h" if dur else "")


class TransportePropuesto(Propuesta):
    tipo: ClassVar[TipoPropuesta] = "TRANSPORTE"

    def validar_datos(self) -> None:
        _entero(self.datos, "precioPorPersona")
        s, l = self.datos.get("fechaHoraSalida"), self.datos.get("fechaHoraLlegada")
        if s and l and l < s:
            raise _error_datos("fechaHoraLlegada", "La llegada es anterior a la salida")

    def calcular_costo_grupo(self, cant: int) -> int | None:
        p = self.datos.get("precioPorPersona")
        return self.costo_estimado if p is None else p * cant

    def obtener_descripcion(self) -> str:
        o, d = self.datos.get("origen"), self.datos.get("destino")
        return f"Transporte: {self.titulo}" + (f" ({o} → {d})" if o and d else "")


class RangoFechasPropuesto(Propuesta):
    tipo: ClassVar[TipoPropuesta] = "FECHAS"

    def validar_datos(self) -> None:
        desde, hasta = self.datos.get("desde"), self.datos.get("hasta")
        if not (isinstance(desde, str) and _FECHA.match(desde) and isinstance(hasta, str) and _FECHA.match(hasta)):
            raise _error_datos("desde", "Indicá desde y hasta (YYYY-MM-DD)")
        if hasta < desde:
            raise _error_datos("hasta", "hasta < desde")

    def cantidad_dias(self) -> int:
        return (date.fromisoformat(self.datos["hasta"]) - date.fromisoformat(self.datos["desde"])).days + 1

    def obtener_descripcion(self) -> str:
        return f"Fechas: {self.datos['desde']} al {self.datos['hasta']} ({self.cantidad_dias()} días)"


CLASES: dict[str, type[Propuesta]] = {c.tipo: c for c in (DestinoPropuesto, AlojamientoPropuesto, ActividadPropuesta, TransportePropuesto, RangoFechasPropuesto)}


def reconstituir(tipo: str, **props: Any) -> Propuesta:
    c = CLASES.get(tipo)
    if not c:
        raise invalido("DECISIONES_TIPO_INVALIDO", f"Tipo de propuesta desconocido: {tipo}")
    return c(**props)


def crear_propuesta(tipo: str, ahora: datetime, **props: Any) -> Propuesta:
    """Factory: crea una propuesta nueva del subtipo correspondiente, validada."""
    p = reconstituir(tipo, id=uuid7(), estado="ABIERTA", fecha_creacion=ahora, **props)
    p.validar()
    return p
