'use client';

import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

export const UMBRAL_VIGENCIA_MS = 120_000;

type Version = { epoch: number; seq: number };

export interface PosicionDto {
  miembroId: string;
  lat: number;
  lon: number;
  precisionMetros: number | null;
  capturadaEn: string;
  recibidaEn: string;
  version: Version;
  consentimientoGeneracion: number;
}

export type Mensaje =
  | ({ tipo: 'posicion:actualizada'; viajeId: string } & PosicionDto)
  | { tipo: 'posicion:eliminada'; viajeId: string; miembroId: string; consentimientoGeneracion: number }
  | { tipo: 'posiciones:snapshot'; viajeId: string; ref: number; posiciones: PosicionDto[] }
  | { tipo: 'posiciones:retiradas' | 'publicacion:cedida'; viajeId: string }
  | { tipo: 'ack'; viajeId?: string; ref: number; estado: 'aceptado' | 'ignorado' | 'rechazado'; code?: string };

type Oyente = { estado(conectado: boolean): void; recibir(mensaje: Mensaje): void };

function urlSocket() {
  return process.env.NEXT_PUBLIC_WS_URL
    || `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/v1/ws`;
}

class ConexionUbicaciones {
  private ws: WebSocket | null = null;
  private apertura: AbortController | null = null;
  private ref = 0;
  private intento = 0;
  private reintentar: ReturnType<typeof setTimeout> | undefined;
  private oyentes = new Set<Oyente>();

  escuchar(oyente: Oyente) {
    this.oyentes.add(oyente);
    this.abrir();
    if (this.ws?.readyState === WebSocket.OPEN) oyente.estado(true);
    return () => {
      this.oyentes.delete(oyente);
      if (!this.oyentes.size) this.cerrar();
    };
  }

  private async abrir() {
    if (this.ws || this.apertura || !this.oyentes.size) return;
    clearTimeout(this.reintentar);
    const apertura = new AbortController();
    this.apertura = apertura;
    let ws: WebSocket;
    try {
      const url = urlSocket();
      if (new URL(url).host === location.host) {
        ws = new WebSocket(url);
      } else {
        const r = await fetch('/api/v1/ws/permiso', { method: 'POST', cache: 'no-store', signal: apertura.signal });
        if (r.status === 401) {
          const error = await r.json();
          if (!apertura.signal.aborted) this.sesionTerminada(error.code === 'SESSION_REPLACED');
          return;
        }
        if (!r.ok) throw new Error('Permiso de conexión no disponible');
        const { permiso } = await r.json();
        if (apertura.signal.aborted) return;
        ws = new WebSocket(url, ['ruta.ubicacion.v1', permiso]);
      }
    } catch {
      if (!apertura.signal.aborted) this.programarReintento();
      return;
    } finally {
      if (this.apertura === apertura) this.apertura = null;
    }
    this.ws = ws;
    ws.onopen = () => {
      if (this.ws !== ws) return;
      this.intento = 0;
      for (const oyente of this.oyentes) oyente.estado(true);
    };
    ws.onmessage = (evento) => {
      if (this.ws !== ws) return;
      const mensaje = JSON.parse(evento.data) as Mensaje;
      for (const oyente of this.oyentes) oyente.recibir(mensaje);
    };
    ws.onclose = async (evento) => {
      if (this.ws !== ws) return;
      for (const oyente of this.oyentes) oyente.estado(false);
      if (evento.code === 4401 || evento.code === 4409) {
        this.sesionTerminada(evento.code === 4409);
        return;
      }
      // El navegador devuelve 1006 cuando el handshake HTTP se rechaza.
      if (evento.code === 1006) {
        try {
          const respuesta = await fetch('/api/v1/auth/estado', { cache: 'no-store' });
          const estado = respuesta.ok ? (await respuesta.json()).sesion : null;
          if (this.ws !== ws) return;
          if (estado === 'inactiva' || estado === 'reemplazada') {
            this.sesionTerminada(estado === 'reemplazada');
            return;
          }
        } catch {
          // Una interrupción de red se reintenta con backoff.
        }
      }
      if (this.ws !== ws) return;
      this.ws = null;
      this.programarReintento();
    };
  }

  private programarReintento() {
    const espera = Math.min(15_000, 500 * 2 ** this.intento++) * (0.8 + Math.random() * 0.4);
    this.reintentar = setTimeout(() => void this.abrir(), espera);
  }

  private sesionTerminada(reemplazada: boolean) {
    this.cerrar();
    window.dispatchEvent(new CustomEvent('sesion-vencida', { detail: reemplazada ? 'SESSION_REPLACED' : undefined }));
  }

  emitir(tipo: string, datos: Record<string, unknown>) {
    if (this.ws?.readyState !== WebSocket.OPEN || this.ws.bufferedAmount > 16_384) return null;
    const ref = ++this.ref;
    this.ws.send(JSON.stringify({ tipo, ref, ...datos }));
    return ref;
  }

  cerrar() {
    this.apertura?.abort();
    this.apertura = null;
    clearTimeout(this.reintentar);
    const ws = this.ws;
    this.ws = null;
    this.intento = 0;
    ws?.close();
    for (const oyente of this.oyentes) oyente.estado(false);
  }
}

export const conexionUbicaciones = new ConexionUbicaciones();

function esPosterior(a: PosicionDto, b: PosicionDto) {
  if (a.consentimientoGeneracion !== b.consentimientoGeneracion) return a.consentimientoGeneracion > b.consentimientoGeneracion;
  if (a.version.epoch !== b.version.epoch) return a.version.epoch > b.version.epoch;
  return a.version.seq > b.version.seq;
}

/** La suscripción vive exactamente lo que la vista del mapa. */
export function usePosiciones(viajeId: string, habilitado: boolean) {
  const qc = useQueryClient();
  const [conectado, setConectado] = useState(false);
  const [posiciones, setPosiciones] = useState<Record<string, PosicionDto>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPosiciones({});
    setConectado(false);
    setError(null);
    if (!habilitado) return;

    let ref: number | null = null;
    let sincronizado = false;
    let reintentar: ReturnType<typeof setTimeout> | undefined;
    const bajas = new Map<string, number>();
    const suscribir = () => {
      ref = conexionUbicaciones.emitir('posiciones:suscribir', { viajeId });
      if (ref === null) reintentar = setTimeout(suscribir, 2_000);
    };
    const quitar = conexionUbicaciones.escuchar({
      estado(disponible) {
        clearTimeout(reintentar);
        sincronizado = false;
        bajas.clear();
        setConectado(false);
        setPosiciones({});
        if (disponible) suscribir();
      },
      recibir(m) {
        if (m.viajeId !== viajeId) return;
        if (m.tipo === 'posiciones:snapshot' && m.ref === ref) {
          sincronizado = true;
          setError(null);
          setConectado(true);
          setPosiciones(Object.fromEntries(m.posiciones.map((posicion) => [posicion.miembroId, posicion])));
        } else if (m.tipo === 'posiciones:retiradas') {
          sincronizado = false;
          setPosiciones({});
          setConectado(false);
          setError('Las ubicaciones ya no están disponibles para este viaje.');
          void qc.invalidateQueries({ queryKey: ['viaje', viajeId] });
        } else if (m.tipo === 'ack' && m.ref === ref && m.estado === 'rechazado') {
          setError(m.code === 'TIEMPO_REAL_VIAJE_NO_AUTORIZADO'
            ? 'Las ubicaciones no están disponibles para este viaje.' : 'No se pudo conectar al mapa en vivo.');
          if (m.code !== 'TIEMPO_REAL_VIAJE_NO_AUTORIZADO') reintentar = setTimeout(suscribir, 2_000);
        } else if (sincronizado && m.tipo === 'posicion:eliminada') {
          bajas.set(m.miembroId, Math.max(m.consentimientoGeneracion, bajas.get(m.miembroId) ?? -1));
          setPosiciones((previas) => {
            const actual = previas[m.miembroId];
            if (!actual || actual.consentimientoGeneracion > m.consentimientoGeneracion) return previas;
            const restantes = { ...previas };
            delete restantes[m.miembroId];
            return restantes;
          });
        } else if (sincronizado && m.tipo === 'posicion:actualizada') {
          if (m.consentimientoGeneracion <= (bajas.get(m.miembroId) ?? -1)) return;
          setPosiciones((previas) => !previas[m.miembroId] || esPosterior(m, previas[m.miembroId])
            ? { ...previas, [m.miembroId]: m } : previas);
        }
      },
    });
    return () => {
      clearTimeout(reintentar);
      conexionUbicaciones.emitir('posiciones:salir', { viajeId });
      quitar();
    };
  }, [viajeId, habilitado, qc]);

  return { posiciones, conectado, error };
}
