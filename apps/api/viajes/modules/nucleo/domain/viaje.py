"""Agregado Viaje y su concepto asociativo MiembroViaje. Invariantes N1, N2, N3 y N5 (CONTEXT.md §6)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from ....shared.domain.errores import conflicto, invalido, no_encontrado, prohibido
from ....shared.domain.ids import uuid7

Rol = Literal["ORGANIZADOR", "INTEGRANTE"]


@dataclass
class MiembroViaje:
    """«concepto asociativo» entre Usuario y Viaje: rol y ubicación compartida son de la relación."""

    id: str
    viaje_id: str
    usuario_id: str
    rol: Rol
    compartiendo_ubicacion: bool
    estado: Literal["ACTIVO", "ABANDONO"]
    unido_en: datetime
    consentimiento_generacion: int = 0

    @property
    def activo(self) -> bool:
        return self.estado == "ACTIVO"

    @property
    def es_organizador(self) -> bool:
        return self.rol == "ORGANIZADOR"

    def activar_ubicacion(self) -> None:
        if not self.activo:
            raise prohibido("NUCLEO_MIEMBRO_INACTIVO", "Ya no formás parte de este viaje")
        if not self.compartiendo_ubicacion:
            self.compartiendo_ubicacion = True
            self.consentimiento_generacion += 1

    def revocar_ubicacion(self) -> None:
        self.compartiendo_ubicacion = False
        self.consentimiento_generacion += 1

    def desactivar_ubicacion(self) -> None:
        if self.compartiendo_ubicacion:
            self.compartiendo_ubicacion = False
            self.consentimiento_generacion += 1


@dataclass
class Viaje:
    id: str
    nombre: str
    descripcion: str | None
    fecha_inicio: str | None
    fecha_fin: str | None
    moneda_base: str
    zona_horaria: str
    estado: Literal["ACTIVO", "FINALIZADO"]
    creado_en: datetime
    miembros: list[MiembroViaje] = field(default_factory=list)
    simplificacion_deudas: bool = False
    lugar_inicial_mapa_id: int | None = None

    @staticmethod
    def crear(nombre: str, moneda_base: str, zona_horaria: str, creador_usuario_id: str, ahora: datetime,
              descripcion: str | None = None, fecha_inicio: str | None = None, fecha_fin: str | None = None,
              lugar_inicial_mapa_id: int | None = None) -> Viaje:
        if not (nombre or "").strip():
            raise invalido("NUCLEO_NOMBRE_REQUERIDO", "El viaje necesita un nombre")
        v = Viaje(uuid7(), nombre.strip(), descripcion, None, None, moneda_base, zona_horaria, "ACTIVO", ahora,
                  lugar_inicial_mapa_id=lugar_inicial_mapa_id)
        if fecha_inicio and fecha_fin:
            v.definir_periodo(fecha_inicio, fecha_fin)
        # N1: quien crea el viaje es su organizador.
        v.miembros.append(MiembroViaje(uuid7(), v.id, creador_usuario_id, "ORGANIZADOR", False, "ACTIVO", ahora))
        return v

    @property
    def miembros_activos(self) -> list[MiembroViaje]:
        return [m for m in self.miembros if m.activo]

    def miembro_de(self, usuario_id: str) -> MiembroViaje | None:
        return next((m for m in self.miembros if m.usuario_id == usuario_id), None)

    def miembro(self, miembro_id: str) -> MiembroViaje:
        m = next((m for m in self.miembros if m.id == miembro_id and m.activo), None)
        if not m:
            raise no_encontrado("NUCLEO_MIEMBRO_NO_ENCONTRADO", "El miembro no pertenece al viaje")
        return m

    def agregar_miembro(self, usuario_id: str, max_miembros: int, ahora: datetime) -> MiembroViaje:
        self._asegurar_activo()
        existente = self.miembro_de(usuario_id)
        if existente and existente.activo:
            raise conflicto("NUCLEO_YA_ES_MIEMBRO", "Ya formás parte de este viaje")  # N2
        if len(self.miembros_activos) >= max_miembros:
            raise conflicto("NUCLEO_VIAJE_COMPLETO", f"El viaje admite como máximo {max_miembros} personas")  # N3
        if existente:
            # Vuelve alguien que había abandonado: se reactiva la misma relación (N2).
            existente.estado, existente.rol = "ACTIVO", "INTEGRANTE"
            return existente
        m = MiembroViaje(uuid7(), self.id, usuario_id, "INTEGRANTE", False, "ACTIVO", ahora)
        self.miembros.append(m)
        return m

    def definir_periodo(self, desde: str, hasta: str) -> None:
        if hasta < desde:
            raise invalido("NUCLEO_PERIODO_INVALIDO", "La fecha de fin es anterior a la de inicio")  # N5
        self.fecha_inicio, self.fecha_fin = desde, hasta

    def incluye_fecha(self, fecha: str) -> bool:
        if not self.fecha_inicio or not self.fecha_fin:
            return True
        return self.fecha_inicio <= fecha <= self.fecha_fin

    def abandonar(self, usuario_id: str, saldo_personal: int) -> None:
        self._asegurar_activo()
        m = self.miembro_de(usuario_id)
        if not m or not m.activo:
            raise no_encontrado("NUCLEO_MIEMBRO_NO_ENCONTRADO", "No formás parte de este viaje")
        if m.es_organizador:
            # N1: siempre al menos un organizador.
            raise conflicto("NUCLEO_ULTIMO_ORGANIZADOR", "Transferí la organización a otro integrante antes de salir")
        if saldo_personal != 0:
            raise conflicto("NUCLEO_SALDO_PENDIENTE", "Para salir, tu saldo debe estar en cero. Saldá lo que debés o te deben en Gastos")
        m.estado = "ABANDONO"
        m.revocar_ubicacion()

    def expulsar(self, organizador_id: str, miembro_id: str, saldo_personal: int) -> None:
        if not self.miembro(organizador_id).es_organizador:
            raise prohibido("PERMISO_SOLO_ORGANIZADOR", "Solo el organizador puede retirar integrantes")
        self.abandonar(self.miembro(miembro_id).usuario_id, saldo_personal)

    def promover_a_organizador(self, miembro_id: str) -> None:
        organizador = next(m for m in self.miembros_activos if m.es_organizador)
        self.transferir_organizacion(organizador.id, miembro_id)

    def transferir_organizacion(self, actual_id: str, nuevo_id: str) -> None:
        self._asegurar_activo()
        actual, nuevo = self.miembro(actual_id), self.miembro(nuevo_id)
        if not actual.es_organizador:
            raise prohibido("PERMISO_SOLO_ORGANIZADOR", "Solo el organizador puede transferir su rol")
        if actual.id == nuevo.id:
            raise invalido("NUCLEO_TRANSFERENCIA_INVALIDA", "Elegí a otro integrante")
        for m in self.miembros_activos:
            m.rol = "INTEGRANTE"
        nuevo.rol = "ORGANIZADOR"

    def finalizar(self) -> None:
        self._asegurar_activo()
        self.estado = "FINALIZADO"
        for m in self.miembros:
            m.revocar_ubicacion()

    def configurar_simplificacion(self, miembro_id: str, habilitada: bool) -> None:
        self._asegurar_activo()
        if not self.miembro(miembro_id).es_organizador:
            raise prohibido("PERMISO_SOLO_ORGANIZADOR", "Solo el organizador puede cambiar la simplificación")
        self.simplificacion_deudas = habilitada

    def _asegurar_activo(self) -> None:
        if self.estado != "ACTIVO":
            raise conflicto("NUCLEO_VIAJE_FINALIZADO", "El viaje ya finalizó")
