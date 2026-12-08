"""Modelo de lectura del mapa: une lugares del itinerario, propuestas, alojamientos y puntos de encuentro (CONTEXT.md §8)."""

from __future__ import annotations

from ...decisiones.public_api import DecisionesQuery
from ...planificacion.public_api import PlanificacionQuery


def _feature(id: str, u: dict, capa: str, estado: str, titulo: str, subtitulo: str | None, ref: str) -> dict:
    return {"type": "Feature", "id": id, "geometry": {"type": "Point", "coordinates": [u["longitud"], u["latitud"]]},
            "properties": {"capa": capa, "estado": estado, "titulo": titulo, "subtitulo": subtitulo, "refId": ref, "lugar": u["nombre"]}}


class MapaQuery:
    def __init__(self, decisiones: DecisionesQuery, planificacion: PlanificacionQuery):
        self.decisiones, self.planificacion = decisiones, planificacion

    async def geojson(self, viaje_id: str) -> dict:
        lugares = await self.decisiones.lugares_propuestos(viaje_id)
        actividades = await self.planificacion.actividades_con_ubicacion(viaje_id)
        puntos = await self.planificacion.puntos_encuentro(viaje_id)
        features = [_feature(f"actividad:{a['id']}", a["ubicacion"], "ACTIVIDAD", "CONFIRMADO", a["titulo"], f"{a['fecha']} {a['horaInicio']}", a["id"]) for a in actividades]
        etiqueta = {"EN_VOTACION": "En votación", "DECIDIDA": "Decidido"}
        features += [_feature(f"propuesta:{l['propuestaId']}", l["ubicacion"], "ALOJAMIENTO" if l["tipo"] == "ALOJAMIENTO" else "PROPUESTA",
                              "CONFIRMADO" if l["estado"] == "DECIDIDA" else "PROPUESTO", l["titulo"], etiqueta.get(l["estado"], "Propuesta"),
                              l["propuestaId"]) for l in lugares]
        features += [_feature(f"punto:{p['id']}", p["ubicacion"], "PUNTO_ENCUENTRO", "CONFIRMADO", p["nombre"], p["fechaHora"], p["id"]) for p in puntos]
        # Recorridos: las actividades de cada día conectadas en orden.
        por_dia: dict[str, list[dict]] = {}
        for a in actividades:
            por_dia.setdefault(a["fecha"], []).append(a)
        recorridos = [{"fecha": f, "coordenadas": [[a["ubicacion"]["longitud"], a["ubicacion"]["latitud"]] for a in acts]}
                      for f, acts in por_dia.items() if len(acts) > 1]
        return {"type": "FeatureCollection", "features": features, "recorridos": recorridos}
