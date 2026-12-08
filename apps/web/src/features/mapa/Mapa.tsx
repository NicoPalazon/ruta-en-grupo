'use client';

import { useQuery } from '@tanstack/react-query';
import maplibregl, { GeoJSONSource, LngLatBounds } from 'maplibre-gl';
import { useEffect, useRef, useState } from 'react';
import { get } from '../../shared/api';
import { haceCuanto, iniciales } from '../../shared/formato';
import { useMapa } from '../../shared/mapa-base';
import type { MapaViaje } from '../../shared/tipos';
import { UMBRAL_VIGENCIA_MS, usePosiciones } from '../../shared/tiempo-real';
import { Aviso, Boton } from '../../shared/ui';
import { useViaje } from '../viajes/ViajeLayout';


const CAPAS = [
  { id: 'ACTIVIDAD', texto: 'Itinerario', color: '#0B7D61' },
  { id: 'PROPUESTA', texto: 'Propuestas', color: '#FF6A3D' },
  { id: 'ALOJAMIENTO', texto: 'Alojamientos', color: '#33184F' },
  { id: 'PUNTO_ENCUENTRO', texto: 'Puntos de encuentro', color: '#B79BD8' },
] as const;

type MarcadorMiembro = {
  marcador: maplibregl.Marker;
  titulo: HTMLElement;
  estado: HTMLElement;
  precision: HTMLElement;
};

/** Mapa del viaje + CU3 (posiciones en vivo, sin recargar). */
export function Mapa() {
  const { viaje, viajeId, ubicacion, yoId, nombre } = useViaje();
  const vivo = usePosiciones(viajeId, viaje.estado === 'ACTIVO');
  const q = useQuery({ queryKey: ['mapa', viajeId], refetchOnMount: 'always', refetchOnWindowFocus: 'always', queryFn: () => get<MapaViaje>(`/viajes/${viajeId}/mapa`) });
  const ref = useRef<HTMLDivElement>(null);
  const lugarInicial = viaje.lugarInicialMapa;
  const mapa = useMapa(ref, lugarInicial ? [lugarInicial.longitud, lugarInicial.latitud] : undefined);
  const [visibles, setVisibles] = useState<Record<string, boolean>>({ ACTIVIDAD: true, PROPUESTA: true, ALOJAMIENTO: true, PUNTO_ENCUENTRO: true, MIEMBROS: true });
  const encuadrado = useRef(false);
  const marcadores = useRef(new Map<string, MarcadorMiembro>());
  const fichaActiva = useRef<maplibregl.Popup | null>(null);
  const [ahora, setAhora] = useState(() => Date.now());
  const animaciones = useRef(new Map<string, number>());
  const [cambiando, setCambiando] = useState(false);
  const [errorCambio, setErrorCambio] = useState<unknown>(null);

  // Capas del viaje (GeoJSON de la API).
  useEffect(() => {
    if (!mapa || !q.data) return;
    const datos = { type: 'FeatureCollection' as const, features: q.data.features.filter((f) => visibles[f.properties.capa]) };
    const recorridos = {
      type: 'FeatureCollection' as const,
      features: visibles.ACTIVIDAD ? q.data.recorridos.map((r) => ({ type: 'Feature' as const, properties: { fecha: r.fecha }, geometry: { type: 'LineString' as const, coordinates: r.coordenadas } })) : [],
    };
    const src = mapa.getSource('viaje') as GeoJSONSource | undefined;
    if (src) {
      src.setData(datos as never);
      (mapa.getSource('recorridos') as GeoJSONSource).setData(recorridos as never);
    } else {
      mapa.addSource('recorridos', { type: 'geojson', data: recorridos as never });
      mapa.addLayer({ id: 'recorridos', type: 'line', source: 'recorridos', paint: { 'line-color': '#0B7D61', 'line-width': 3, 'line-dasharray': [2, 1.5], 'line-opacity': 0.7 } });
      mapa.addSource('viaje', { type: 'geojson', data: datos as never });
      mapa.addLayer({
        id: 'lugares',
        type: 'circle',
        source: 'viaje',
        paint: {
          'circle-radius': ['case', ['==', ['get', 'estado'], 'CONFIRMADO'], 9, 7],
          'circle-color': ['match', ['get', 'capa'], 'ACTIVIDAD', '#0B7D61', 'PROPUESTA', '#FF6A3D', 'ALOJAMIENTO', '#33184F', 'PUNTO_ENCUENTRO', '#B79BD8', '#1C1526'],
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': ['case', ['==', ['get', 'estado'], 'CONFIRMADO'], 3, 1.5],
          'circle-opacity': ['case', ['==', ['get', 'estado'], 'CONFIRMADO'], 1, 0.85],
        },
      });
      mapa.on('click', 'lugares', (e) => {
        const f = e.features?.[0];
        if (!f) return;
        const p = f.properties as { titulo: string; subtitulo: string | null; lugar: string; refId: string; capa: string };
        const div = document.createElement('div');
        div.className = 'popup';
        const t = document.createElement('strong');
        t.textContent = p.titulo;
        const s = document.createElement('span');
        s.textContent = [p.subtitulo, p.lugar].filter(Boolean).join(', ');
        div.append(t, s);
        if (p.capa !== 'PUNTO_ENCUENTRO') {
          const enlace = document.createElement('a');
          const id = encodeURIComponent(p.refId);
          const actividad = p.capa === 'ACTIVIDAD';
          enlace.href = actividad ? `/viajes/${viajeId}/itinerario?actividad=${id}#actividad-${id}` : `/viajes/${viajeId}/decidir?vista=propuestas&propuesta=${id}`;
          enlace.textContent = actividad ? 'Ver actividad' : 'Ver propuesta';
          div.append(enlace);
        }
        new maplibregl.Popup({ offset: 12 }).setLngLat((f.geometry as GeoJSON.Point).coordinates as [number, number]).setDOMContent(div).addTo(mapa);
      });
      mapa.on('mouseenter', 'lugares', () => (mapa.getCanvas().style.cursor = 'pointer'));
      mapa.on('mouseleave', 'lugares', () => (mapa.getCanvas().style.cursor = ''));
    }
    if (!lugarInicial && !encuadrado.current && q.data.features.length) {
      const b = new LngLatBounds();
      for (const f of q.data.features) b.extend(f.geometry.coordinates);
      mapa.fitBounds(b, { padding: 60, maxZoom: 14, duration: 0 });
      encuadrado.current = true;
    }
  }, [lugarInicial, mapa, q.data, visibles, viajeId]);

  // Interpolar solo entre dos puntos conocidos y respetar la preferencia de movimiento.
  useEffect(() => {
    const items = marcadores.current;
    const frames = animaciones.current;
    return () => {
      for (const frame of frames.values()) cancelAnimationFrame(frame);
      for (const { marcador } of items.values()) marcador.remove();
      frames.clear();
      items.clear();
    };
  }, [mapa]);
  useEffect(() => {
    if (!mapa) return;
    const actuales = marcadores.current;
    const frames = animaciones.current;
    const reducir = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const pos = visibles.MIEMBROS ? vivo.posiciones : {};
    for (const [id, { marcador }] of actuales) {
      if (!pos[id]) {
        const frame = frames.get(id);
        if (frame !== undefined) cancelAnimationFrame(frame);
        frames.delete(id);
        marcador.remove();
        actuales.delete(id);
      }
    }
    for (const p of Object.values(pos)) {
      const id = p.miembroId;
      let item = actuales.get(id);
      if (!item) {
        const el = document.createElement('div');
        el.className = 'miembro-vivo';
        el.setAttribute('role', 'button');
        el.setAttribute('aria-expanded', 'false');
        const titulo = document.createElement('strong');
        const estado = document.createElement('span');
        const precision = document.createElement('span');
        const cerrar = document.createElement('button');
        cerrar.type = 'button';
        cerrar.className = 'popup-miembro-cerrar';
        cerrar.textContent = '×';
        cerrar.setAttribute('aria-label', 'Cerrar detalle de ubicación');
        const contenido = document.createElement('div');
        contenido.className = 'popup';
        contenido.append(titulo, estado, precision, cerrar);
        const ficha = new maplibregl.Popup({ className: 'popup-miembro', closeButton: false, offset: 23 })
          .setDOMContent(contenido);
        const cerrarFicha = () => {
          ficha.remove();
          el.focus();
        };
        const cerrarConEscape = (ev: KeyboardEvent) => {
          if (ev.key === 'Escape' && ficha.isOpen()) cerrarFicha();
        };
        cerrar.addEventListener('click', cerrarFicha);
        contenido.addEventListener('keydown', cerrarConEscape);
        el.addEventListener('keydown', cerrarConEscape);
        ficha.on('open', () => {
          fichaActiva.current?.remove();
          fichaActiva.current = ficha;
          el.setAttribute('aria-expanded', 'true');
        });
        ficha.on('close', () => {
          if (fichaActiva.current === ficha) fichaActiva.current = null;
          el.setAttribute('aria-expanded', 'false');
        });
        const marcador = new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).setPopup(ficha).addTo(mapa);
        item = { marcador, titulo, estado, precision };
        actuales.set(id, item);
      }
      const { marcador, titulo, estado, precision } = item;
      const elemento = marcador.getElement();
      const destino = `${p.lon},${p.lat}`;
      if (elemento.dataset.destino !== destino) {
        elemento.dataset.destino = destino;
        const frame = frames.get(id);
        if (frame !== undefined) cancelAnimationFrame(frame);
        const origen = marcador.getLngLat();
        if (reducir || Math.abs(p.lon - origen.lng) > 180) {
          marcador.setLngLat([p.lon, p.lat]);
          frames.delete(id);
        } else if (origen.lng !== p.lon || origen.lat !== p.lat) {
          const inicio = performance.now();
          const mover = (instante: number) => {
            const t = Math.min(1, (instante - inicio) / 180);
            marcador.setLngLat([origen.lng + (p.lon - origen.lng) * t, origen.lat + (p.lat - origen.lat) * t]);
            if (t < 1) frames.set(id, requestAnimationFrame(mover));
            else frames.delete(id);
          };
          frames.set(id, requestAnimationFrame(mover));
        }
      }
      const desactualizada = ahora - Date.parse(p.recibidaEn) >= UMBRAL_VIGENCIA_MS;
      const nombreMiembro = nombre(id);
      elemento.textContent = iniciales(nombreMiembro);
      elemento.setAttribute('aria-label', `Ubicación de ${nombreMiembro}`);
      titulo.textContent = nombreMiembro;
      estado.textContent = `${desactualizada ? 'Última ubicación conocida' : 'Ubicación actualizada'} · ${haceCuanto(p.recibidaEn)}`;
      precision.hidden = p.precisionMetros === null;
      precision.textContent = p.precisionMetros === null ? '' : `Precisión GPS ±${Math.round(p.precisionMetros)} m`;
      elemento.classList.toggle('miembro-desactualizado', desactualizada);
      elemento.classList.toggle('miembro-yo', id === yoId);
    }
  }, [ahora, mapa, nombre, vivo.posiciones, visibles.MIEMBROS, yoId]);

  useEffect(() => {
    const t = setInterval(() => setAhora(Date.now()), 5_000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="mapa-pagina">
      <div className="mapa-marco">
        <div ref={ref} className="mapa" role="region" aria-label="Mapa del viaje" />
        {!mapa && <p className="mapa-cargando" aria-live="polite">Cargando mapa…</p>}
      </div>
      <aside className="mapa-panel">
        <div className="compartir">
          <div>
            <p className="compartir-titulo">{ubicacion.compartiendo ? 'Estás compartiendo tu ubicación' : 'Tu ubicación no se comparte'}</p>
            <small className="tenue">El grupo puede ver tu última ubicación aun si cerrás la web. Se borra al dejar de compartir, perder acceso al viaje o archivarlo.</small>
          </div>
          <Boton
            variante={ubicacion.compartiendo ? 'secundario' : 'primario'}
            disabled={cambiando || ubicacion.bajaPendiente || viaje.estado !== 'ACTIVO'}
            aria-pressed={ubicacion.compartiendo}
            onClick={async () => {
              setCambiando(true);
              setErrorCambio(null);
              try {
                await ubicacion.cambiar(!ubicacion.compartiendo);
              } catch (e) {
                if (!ubicacion.compartiendo) setErrorCambio(e instanceof Error ? e.message : e);
              } finally {
                setCambiando(false);
              }
            }}
          >
            {ubicacion.compartiendo ? 'Dejar de compartir' : 'Compartir mi ubicación'}
          </Boton>
        </div>
        {ubicacion.bajaPendiente && <p className="aviso aviso-atencion" role="status">Baja pendiente. La última ubicación sigue visible hasta que el servidor confirme.</p>}
        <Aviso error={errorCambio ?? ubicacion.error ?? vivo.error} />
        {viaje.estado === 'ACTIVO' && !vivo.conectado && !vivo.error && <p className="tenue" role="status">Conectando al mapa en vivo…</p>}
        <fieldset className="leyenda">
          <legend>En el mapa</legend>
          {CAPAS.map((c) => (
            <label key={c.id} className="casilla">
              <input type="checkbox" checked={visibles[c.id]} onChange={(e) => setVisibles({ ...visibles, [c.id]: e.target.checked })} />
              <span className="leyenda-color" style={{ background: c.color }} aria-hidden="true" />
              {c.texto}
            </label>
          ))}
          <label className="casilla">
            <input type="checkbox" checked={visibles.MIEMBROS} onChange={(e) => setVisibles({ ...visibles, MIEMBROS: e.target.checked })} />
            <span className="leyenda-color leyenda-vivo" aria-hidden="true" />
            Ubicaciones del grupo ({Object.keys(vivo.posiciones).length})
          </label>
          <small className="tenue">Los puntos más chicos y transparentes son propuestas sin confirmar.</small>
        </fieldset>
        {mapa && visibles.MIEMBROS && Object.keys(vivo.posiciones).length > 0 && (
          <details className="buscar-miembro-mapa">
            <summary>Encontrar integrante</summary>
            <ul className="mini">
              {Object.values(vivo.posiciones).map(({ miembroId, lon, lat }) => (
                <li key={miembroId}>
                  <button className="enlace" type="button" onClick={() => {
                    const marcador = marcadores.current.get(miembroId)?.marcador;
                    if (!marcador) return;
                    mapa.jumpTo({ center: [lon, lat] });
                    if (!marcador.getPopup().isOpen()) marcador.togglePopup();
                  }}>{nombre(miembroId)}</button>
                </li>
              ))}
            </ul>
          </details>
        )}
        <Aviso error={q.error} />
      </aside>
    </div>
  );
}
