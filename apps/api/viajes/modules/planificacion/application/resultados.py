"""Entrada pública de comandos locales. El llamador confirma la unidad de trabajo."""
from ...nucleo.public_api import MiembrosQuery
from ..domain.organizacion import ParticipacionActividad
from .puertos import ItinerarioRepositorio, ParticipacionRepositorio, PuntoEncuentroRepositorio


class ActividadesDesdeResultados:
    def __init__(self, itinerarios: ItinerarioRepositorio, participaciones: ParticipacionRepositorio,
                 puntos: PuntoEncuentroRepositorio, miembros: MiembrosQuery):
        self.itinerarios, self.participaciones, self.puntos, self.miembros = itinerarios, participaciones, puntos, miembros

    async def incorporar(self, viaje_id: str, decision_id: str, propuesta: dict) -> None:
        if propuesta["tipo"] != "ACTIVIDAD":
            return
        info = await self.miembros.info(viaje_id)
        it = await self.itinerarios.cargar(viaje_id, info["fechaInicio"], info["fechaFin"])
        datos = propuesta["datos"]
        ubicacion_id = propuesta.get("ubicacionId")
        if datos.get("fecha") and datos.get("horaInicio") and datos.get("duracionEstimadaMin"):
            a, _ = it.programar(datos["fecha"], propuesta["titulo"], datos["horaInicio"], datos["duracionEstimadaMin"],
                               decision_id=decision_id, ubicacion_id=ubicacion_id)
        else:
            a = it.incorporar_pendiente(propuesta["titulo"], decision_id, datos.get("duracionEstimadaMin"), ubicacion_id)
        await self.itinerarios.guardar(it)
        for id in await self.miembros.ids_de_miembros(viaje_id):
            await self.participaciones.guardar(ParticipacionActividad(a.id, id, "CONFIRMADA"))

    async def retirar(self, viaje_id: str, decision_id: str) -> None:
        it = await self.itinerarios.cargar(viaje_id, None, None)
        for a in it.todas():
            if a.decision_id == decision_id and a.activa:
                it.cancelar(a.id)
                p = await self.puntos.por_actividad(viaje_id, a.id)
                if p:
                    p.activo = False
                    await self.puntos.guardar(p)
        await self.itinerarios.guardar(it)
