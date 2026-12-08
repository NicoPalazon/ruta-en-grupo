'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError, get, put } from './api';
import { useSesion } from './sesion';
import { conexionUbicaciones } from './tiempo-real';
import type { ViajeDetalle, ViajeResumen } from './tipos';

interface Gps {
  error: string | null;
  bajas: string[];
  cambiar(viaje: string, activar: boolean): Promise<void>;
}

type Lectura = { lat: number; lon: number; precisionMetros: number; capturadaEn: string };

const GpsCtx = createContext<Gps | null>(null);
const OPCIONES_GPS: PositionOptions = { enableHighAccuracy: true, maximumAge: 0, timeout: 20_000 };

function desplazamiento(a: Lectura, b: Lectura) {
  const rad = Math.PI / 180;
  const lat = a.lat * rad;
  const deltaLat = (b.lat - a.lat) * rad;
  const deltaLon = (b.lon - a.lon) * rad;
  const h = Math.sin(deltaLat / 2) ** 2 + Math.cos(lat) * Math.cos(b.lat * rad) * Math.sin(deltaLon / 2) ** 2;
  return 12_742_000 * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Sigue montado entre secciones, viajes y páginas de cuenta. Un solo watch por pestaña. */
export function UbicacionProvider({ children }: { children: ReactNode }) {
  const { usuario } = useSesion();
  const qc = useQueryClient();
  const viajes = useQuery({ queryKey: ['viajes'], enabled: Boolean(usuario), queryFn: () => get<ViajeResumen[]>('/viajes') });
  const [error, setError] = useState<string | null>(null);
  const [bajas, setBajas] = useState<string[]>([]);
  const [propietario, setPropietario] = useState<string | null>(null);
  const bloqueados = useRef(new Set<string>());
  const enviando = useRef(new Set<string>());
  const clave = usuario ? `ruta.ubicacion.bajas.${usuario.id}` : null;

  const guardarBajas = useCallback(() => {
    const ids = Array.from(bloqueados.current);
    setBajas(ids);
    if (clave) {
      try {
        if (ids.length) localStorage.setItem(clave, JSON.stringify(ids));
        else localStorage.removeItem(clave);
      } catch { /* Una pestaña sin almacenamiento mantiene el pendiente en memoria. */ }
    }
  }, [clave]);

  useEffect(() => {
    let pendientes: string[] = [];
    if (clave) {
      try {
        const guardado: unknown = JSON.parse(localStorage.getItem(clave) ?? '[]');
        if (Array.isArray(guardado)) pendientes = guardado.filter((valor) => typeof valor === 'string');
      } catch { /* Almacenamiento opcional. */ }
    }
    bloqueados.current = new Set(pendientes);
    enviando.current = new Set();
    setBajas(pendientes);
    setPropietario(clave);
    setError(null);
  }, [clave]);

  const cambiar = useCallback(async (viaje: string, activar: boolean) => {
    if (enviando.current.has(viaje)) return;
    if (!activar) {
      bloqueados.current.add(viaje);
      guardarBajas();
      conexionUbicaciones.emitir('publicacion:liberar', { viajeId: viaje });
    }
    const operaciones = enviando.current;
    operaciones.add(viaje);
    try {
      if (activar) {
        if (!navigator.geolocation) throw new Error('Este navegador no ofrece ubicación.');
        await new Promise<void>((resolve, reject) => navigator.geolocation.getCurrentPosition(
          () => resolve(),
          e => reject(new Error(e.code === e.PERMISSION_DENIED ? 'El navegador no dio permiso para compartir tu ubicación.' : 'No pudimos obtener tu ubicación. Volvé a intentar.')),
          OPCIONES_GPS,
        ));
        if (enviando.current !== operaciones) return;
      }
      await put(`/viajes/${viaje}/yo/ubicacion`, { activar });
    } catch (e) {
      const yaRetirada = !activar && e instanceof ApiError && (e.status === 404 || e.code === 'NUCLEO_VIAJE_FINALIZADO');
      if (!yaRetirada) throw e;
    } finally {
      operaciones.delete(viaje);
    }
    if (enviando.current !== operaciones) return;
    qc.setQueryData<ViajeResumen[]>(['viajes'], (anterior) =>
      anterior?.map((v) => v.id === viaje ? { ...v, compartiendoUbicacion: activar } : v));
    qc.setQueryData<ViajeDetalle>(['viaje', viaje], (anterior) => anterior
      ? { ...anterior, yo: { ...anterior.yo, compartiendoUbicacion: activar } } : anterior);
    bloqueados.current.delete(viaje);
    guardarBajas();
    void Promise.all([qc.invalidateQueries({ queryKey: ['viaje', viaje] }), qc.invalidateQueries({ queryKey: ['viajes'] })]);
  }, [guardarBajas, qc]);

  useEffect(() => {
    if (!clave || clave !== propietario || !bajas.length) return;
    const reintentar = () => {
      if (navigator.onLine) {
        for (const viaje of bajas) void cambiar(viaje, false).catch(() => { /* Conserva la baja pendiente. */ });
      }
    };
    const intervalo = setInterval(reintentar, 5_000);
    window.addEventListener('online', reintentar);
    return () => {
      clearInterval(intervalo);
      window.removeEventListener('online', reintentar);
    };
  }, [bajas, cambiar, clave, propietario]);

  const viajesActivos = (clave && clave === propietario ? viajes.data ?? [] : [])
    .filter((viaje) => viaje.compartiendoUbicacion && !bajas.includes(viaje.id))
    .map((viaje) => viaje.id).sort().join(',');

  useEffect(() => {
    if (!viajesActivos) return;
    const ids = viajesActivos.split(',');
    if (!navigator.geolocation) {
      setError('Este dispositivo no ofrece ubicación al navegador.');
      return;
    }

    let watch: number | null = null;
    let ultima: Lectura | null = null;
    const enviados = new Map<string, { lectura: Lectura; instante: number; ref: number }>();
    const publicar = () => {
      if (!ultima || document.visibilityState !== 'visible' || Date.now() - Date.parse(ultima.capturadaEn) > 45_000) return;
      for (const viajeId of ids) {
        if (bloqueados.current.has(viajeId)) continue;
        const previo = enviados.get(viajeId);
        const instante = performance.now();
        if (previo && (instante - previo.instante < 2_500 ||
          previo.lectura.capturadaEn === ultima.capturadaEn || desplazamiento(previo.lectura, ultima) < 5)) continue;
        const ref = conexionUbicaciones.emitir('posicion:reportar', { viajeId, ...ultima });
        if (ref !== null) enviados.set(viajeId, { lectura: ultima, instante, ref });
      }
    };

    const detener = () => {
      if (watch !== null) navigator.geolocation.clearWatch(watch);
      watch = null;
      for (const viajeId of ids) conexionUbicaciones.emitir('publicacion:liberar', { viajeId });
    };

    const observar = () => {
      if (document.visibilityState !== 'visible') {
        detener();
        ultima = null;
        return;
      }
      if (watch !== null) return;
      watch = navigator.geolocation.watchPosition((posicion) => {
        if (posicion.coords.accuracy > 250) {
          setError('Esperando una lectura GPS más precisa.');
          return;
        }
        setError(null);
        ultima = {
          lat: posicion.coords.latitude, lon: posicion.coords.longitude, precisionMetros: posicion.coords.accuracy,
          capturadaEn: new Date(posicion.timestamp).toISOString(),
        };
        publicar();
      }, (e) => {
        setError(e.code === e.PERMISSION_DENIED
          ? 'El navegador no dio permiso para usar tu ubicación. Podés habilitarlo en la configuración del sitio.'
          : 'Buscando señal de GPS…');
      }, OPCIONES_GPS);
    };

    const quitar = conexionUbicaciones.escuchar({
      estado(conectado) {
        if (conectado) {
          enviados.clear();
          publicar();
        }
      },
      recibir(m) {
        if (!m.viajeId || !ids.includes(m.viajeId)) return;
        if (m.tipo === 'publicacion:cedida') enviados.delete(m.viajeId);
        if (m.tipo !== 'ack' || enviados.get(m.viajeId)?.ref !== m.ref) return;
        if (m.code === 'TIEMPO_REAL_OTRA_PESTANA' || m.code === 'TIEMPO_REAL_FRECUENCIA') enviados.delete(m.viajeId);
        if (m.estado === 'rechazado') {
          enviados.delete(m.viajeId);
          if (m.code === 'TIEMPO_REAL_UBICACION_DESACTIVADA' || m.code === 'TIEMPO_REAL_VIAJE_NO_AUTORIZADO') {
            void qc.invalidateQueries({ queryKey: ['viajes'] });
            void qc.invalidateQueries({ queryKey: ['viaje', m.viajeId] });
          }
        }
      },
    });
    const intervalo = setInterval(publicar, 2_500);
    document.addEventListener('visibilitychange', observar);
    observar();
    return () => {
      detener();
      quitar();
      clearInterval(intervalo);
      document.removeEventListener('visibilitychange', observar);
    };
  }, [viajesActivos, qc]);

  const valor = useMemo(() => ({ error, bajas, cambiar }), [error, bajas, cambiar]);
  return <GpsCtx.Provider value={valor}>{children}</GpsCtx.Provider>;
}

export function useUbicacionGps() {
  const ctx = useContext(GpsCtx);
  if (!ctx) throw new Error('Falta el controlador de ubicación');
  return ctx;
}
