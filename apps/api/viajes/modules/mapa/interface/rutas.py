from fastapi import APIRouter, Depends

from ...decisiones.http_api import decisiones_query
from ...decisiones.public_api import DecisionesQuery
from ...nucleo.http_api import miembro_actual
from ...nucleo.public_api import MiembroContexto
from ...planificacion.http_api import planificacion_query
from ...planificacion.public_api import PlanificacionQuery
from ..application.mapa import MapaQuery
from .esquemas import MapaSalida

router = APIRouter(prefix="/viajes/{viajeId}", tags=["mapa"])


@router.get("/mapa", response_model=MapaSalida, summary="GeoJSON del viaje: itinerario, propuestas, alojamientos, puntos de encuentro y recorridos")
async def mapa(m: MiembroContexto = Depends(miembro_actual), dq: DecisionesQuery = Depends(decisiones_query),
               pq: PlanificacionQuery = Depends(planificacion_query)):
    return await MapaQuery(dq, pq).geojson(m.viaje_id)
