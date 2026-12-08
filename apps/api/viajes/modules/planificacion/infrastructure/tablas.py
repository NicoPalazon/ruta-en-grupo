from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from ....shared.infrastructure.db import metadata_de

metadata = metadata_de("planificacion")
U = UUID(as_uuid=False)

ubicacion = Table(
    "ubicacion", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, ForeignKey("nucleo.viaje.id"), nullable=False),
    Column("nombre", Text, nullable=False),
    Column("direccion", Text),
    Column("latitud", Float, nullable=False),
    Column("longitud", Float, nullable=False),
    UniqueConstraint("viaje_id", "id", name="ubicacion_viaje_id_uq"),
    UniqueConstraint("viaje_id", "nombre", "direccion", "latitud", "longitud",
                     name="ubicacion_datos_uq", postgresql_nulls_not_distinct=True),
    CheckConstraint("latitud BETWEEN -90 AND 90 AND longitud BETWEEN -180 AND 180", name="ubicacion_coordenadas_ck"),
    CheckConstraint("length(trim(nombre)) > 0", name="ubicacion_nombre_ck"),
)

# El Itinerario es 1:1 con el Viaje: se identifica por viaje_id y se compone de sus días.
dia_viaje = Table(
    "dia_viaje", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False),
    Column("fecha", Date, nullable=False),
    Column("notas", Text),
    UniqueConstraint("viaje_id", "fecha", name="dia_viaje_viaje_fecha_uq"),
)

actividad_planificada = Table(
    "actividad_planificada", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False, index=True),
    Column("dia_id", U, ForeignKey("planificacion.dia_viaje.id", ondelete="CASCADE"), nullable=True, index=True),
    Column("decision_id", U),
    Column("titulo", Text, nullable=False),
    Column("hora_inicio", Text),
    Column("duracion_min", Integer),
    Column("notas", Text),
    Column("orden", Integer, nullable=False),
    Column("ubicacion_id", U),
    ForeignKeyConstraint(["viaje_id", "ubicacion_id"], ["planificacion.ubicacion.viaje_id", "planificacion.ubicacion.id"], name="actividad_ubicacion_fk"),
    Index("actividad_ubicacion_idx", "viaje_id", "ubicacion_id"),
    Column("estado", Text, nullable=False),
)

participacion_actividad = Table(
    "participacion_actividad", metadata,
    Column("actividad_id", U, ForeignKey("planificacion.actividad_planificada.id", ondelete="CASCADE"), nullable=False),
    Column("miembro_id", U, nullable=False),
    Column("estado", Text, nullable=False),
    Column("observacion", Text),
    PrimaryKeyConstraint("actividad_id", "miembro_id"),
)

reserva = Table(
    "reserva", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False, index=True),
    Column("tipo", Text, nullable=False),
    Column("proveedor", Text, nullable=False),
    Column("codigo_reserva", Text),
    Column("fecha_reserva", Date, nullable=False),
    Column("importe", BigInteger, nullable=False),
    Column("moneda", Text, ForeignKey("finanzas.moneda.codigo"), nullable=False),
    Column("estado", Text, nullable=False),
    Column("comprobante_url", Text),
    Column("actividad_id", U, ForeignKey("planificacion.actividad_planificada.id", ondelete="SET NULL")),
    Column("notas", Text),
    Column("registrada_por_miembro_id", U, nullable=False),
)

tarea = Table(
    "tarea", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False, index=True),
    Column("titulo", Text, nullable=False),
    Column("descripcion", Text),
    Column("fecha_limite", Date),
    Column("estado", Text, nullable=False),
    Column("responsable_id", U),
    Column("creada_por_miembro_id", U, nullable=False),
)

punto_encuentro = Table(
    "punto_encuentro", metadata,
    Column("id", U, primary_key=True),
    Column("viaje_id", U, nullable=False, index=True),
    Column("actividad_id", U, ForeignKey("planificacion.actividad_planificada.id", ondelete="CASCADE"), nullable=False),
    Column("nombre", Text, nullable=False),
    Column("fecha_hora", DateTime(timezone=True), nullable=False),
    Column("ubicacion_id", U, nullable=False),
    ForeignKeyConstraint(["viaje_id", "ubicacion_id"], ["planificacion.ubicacion.viaje_id", "planificacion.ubicacion.id"], name="punto_ubicacion_fk"),
    Index("punto_ubicacion_idx", "viaje_id", "ubicacion_id"),
    Column("activo", Boolean, nullable=False, server_default="true"),
    UniqueConstraint("actividad_id", name="punto_encuentro_actividad_uq"),
)
