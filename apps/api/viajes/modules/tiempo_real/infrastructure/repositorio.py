from sqlalchemy import delete, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..domain.posicion import PosicionCompartida
from .tablas import ultima_ubicacion as tabla


class SqlPosicionStore:
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, p: PosicionCompartida) -> None:
        cmd = insert(tabla).values(
            viaje_id=p.viaje_id, miembro_id=p.miembro_id, latitud=p.latitud, longitud=p.longitud,
            precision=p.precision, capturada_en=p.capturada_en, recibida_en=p.recibida_en,
            consentimiento_generacion=p.consentimiento_generacion, process_epoch=p.process_epoch, event_seq=p.event_seq,
        )
        columnas = set(tabla.c.keys()) - {"viaje_id", "miembro_id"}
        await self.s.execute(cmd.on_conflict_do_update(
            index_elements=[tabla.c.viaje_id, tabla.c.miembro_id],
            set_={columna: cmd.excluded[columna] for columna in columnas},
            where=(tuple_(tabla.c.process_epoch, tabla.c.event_seq) < tuple_(cmd.excluded.process_epoch, cmd.excluded.event_seq))
            & or_(tabla.c.capturada_en < cmd.excluded.capturada_en,
                  tabla.c.consentimiento_generacion != cmd.excluded.consentimiento_generacion),
        ))

    async def ultima_captura(self, viaje_id: str, miembro_id: str, generacion: int):
        return (await self.s.execute(select(tabla.c.capturada_en).where(
            tabla.c.viaje_id == viaje_id, tabla.c.miembro_id == miembro_id,
            tabla.c.consentimiento_generacion == generacion,
        ))).scalar_one_or_none()

    async def listar(self, viaje_id: str, generaciones: dict[str, int]) -> list[dict]:
        if not generaciones:
            return []
        filas = (await self.s.execute(select(tabla).where(
            tabla.c.viaje_id == viaje_id,
            tuple_(tabla.c.miembro_id, tabla.c.consentimiento_generacion).in_(list(generaciones.items())),
        ))).all()
        return [
            {"miembroId": r.miembro_id, "lat": r.latitud, "lon": r.longitud, "precisionMetros": r.precision,
             "capturadaEn": r.capturada_en.isoformat(), "recibidaEn": r.recibida_en.isoformat(),
             "version": {"epoch": r.process_epoch, "seq": r.event_seq},
             "consentimientoGeneracion": r.consentimiento_generacion}
            for r in filas
        ]

    async def eliminar(self, viaje_id: str, miembro_id: str | None) -> None:
        cmd = delete(tabla).where(tabla.c.viaje_id == viaje_id)
        if miembro_id is not None:
            cmd = cmd.where(tabla.c.miembro_id == miembro_id)
        await self.s.execute(cmd)
