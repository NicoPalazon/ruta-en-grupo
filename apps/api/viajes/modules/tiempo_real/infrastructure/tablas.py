from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, Double, Sequence, Table
from sqlalchemy.dialects.postgresql import UUID

from ....shared.infrastructure.db import metadata_de

metadata = metadata_de("tiempo_real")
epoch = Sequence("process_epoch", metadata=metadata)

ultima_ubicacion = Table(
    "ultima_ubicacion", metadata,
    Column("viaje_id", UUID(as_uuid=False), primary_key=True),
    Column("miembro_id", UUID(as_uuid=False), primary_key=True),
    Column("latitud", Double, nullable=False),
    Column("longitud", Double, nullable=False),
    Column("precision", Double),
    Column("capturada_en", DateTime(timezone=True), nullable=False),
    Column("recibida_en", DateTime(timezone=True), nullable=False),
    Column("consentimiento_generacion", BigInteger, nullable=False),
    Column("process_epoch", BigInteger, nullable=False),
    Column("event_seq", BigInteger, nullable=False),
    CheckConstraint("latitud BETWEEN -90 AND 90", name="ultima_ubicacion_lat_ck"),
    CheckConstraint("longitud BETWEEN -180 AND 180", name="ultima_ubicacion_lon_ck"),
    CheckConstraint("precision BETWEEN 0 AND 100000", name="ultima_ubicacion_precision_ck"),
)
