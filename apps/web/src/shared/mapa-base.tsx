'use client';

import maplibregl, { Map as MapaML, StyleSpecification } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useEffect, useRef, useState } from 'react';
import type { UbicacionDto } from './tipos';
import { Boton, Campo } from './ui';

/**
 * Actor "Servicio de mapas": tiles de OpenStreetMap detrás de este único componente.
 * Cambiar de proveedor (MapTiler, Mapbox…) es cambiar este estilo. CONTEXT.md §8.
 */
export const ESTILO_MAPA: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      maxzoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    },
  },
  layers: [
    { id: 'fondo', type: 'background', paint: { 'background-color': '#e9e6ee' } },
    { id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-saturation': -0.45, 'raster-contrast': -0.05 } },
  ],
};

/** Centro por defecto: Bariloche. */
export const CENTRO_DEFECTO: [number, number] = [-71.31, -41.13];

export function useMapa(contenedor: React.RefObject<HTMLDivElement | null>, centro: [number, number] = CENTRO_DEFECTO, zoom = 11) {
  const [mapa, setMapa] = useState<MapaML | null>(null);
  useEffect(() => {
    if (!contenedor.current) return;
    const m = new maplibregl.Map({ container: contenedor.current, style: ESTILO_MAPA, center: centro, zoom, attributionControl: { compact: true } });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    m.on('load', () => setMapa(m));
    return () => {
      m.remove();
      setMapa(null);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return mapa;
}

/** Elegir un lugar tocando el mapa (para propuestas, actividades y puntos de encuentro). */
export function SelectorUbicacion({ valor, alCambiar, centro }: { valor: UbicacionDto | null; alCambiar: (u: UbicacionDto | null) => void; centro?: [number, number] }) {
  const ref = useRef<HTMLDivElement>(null);
  const mapa = useMapa(ref, valor ? [valor.longitud, valor.latitud] : centro, 12);
  const marcador = useRef<maplibregl.Marker | null>(null);
  const [nombre, setNombre] = useState(valor?.nombre ?? '');
  const punto = useRef<{ lat: number; lng: number } | null>(valor ? { lat: valor.latitud, lng: valor.longitud } : null);

  useEffect(() => {
    if (!mapa) return;
    const poner = (lng: number, lat: number) => {
      marcador.current ??= new maplibregl.Marker({ color: '#FF6A3D' });
      marcador.current.setLngLat([lng, lat]).addTo(mapa);
    };
    if (punto.current) poner(punto.current.lng, punto.current.lat);
    const click = (e: maplibregl.MapMouseEvent) => {
      punto.current = { lat: Number(e.lngLat.lat.toFixed(6)), lng: Number(e.lngLat.lng.toFixed(6)) };
      poner(punto.current.lng, punto.current.lat);
      alCambiar({ nombre: nombre || 'Lugar elegido', direccion: null, latitud: punto.current.lat, longitud: punto.current.lng });
    };
    mapa.on('click', click);
    return () => {
      mapa.off('click', click);
    };
  }, [mapa, nombre, alCambiar]);

  return (
    <div className="selector-ubicacion">
      <Campo
        etiqueta="Nombre del lugar"
        placeholder="Ej.: Refugio Frey"
        value={nombre}
        onChange={(e) => {
          setNombre(e.target.value);
          if (punto.current) alCambiar({ nombre: e.target.value || 'Lugar elegido', direccion: null, latitud: punto.current.lat, longitud: punto.current.lng });
        }}
      />
      <div ref={ref} className="selector-ubicacion-mapa" aria-label="Tocá el mapa para marcar el lugar" />
      <div className="selector-ubicacion-pie">
        <small>{punto.current ? `Marcado en ${punto.current.lat.toFixed(4)}, ${punto.current.lng.toFixed(4)}` : 'Tocá el mapa para marcar el lugar.'}</small>
        {punto.current && (
          <Boton
            type="button"
            variante="fantasma"
            onClick={() => {
              punto.current = null;
              marcador.current?.remove();
              marcador.current = null;
              alCambiar(null);
            }}
          >
            Quitar lugar
          </Boton>
        )}
      </div>
    </div>
  );
}
