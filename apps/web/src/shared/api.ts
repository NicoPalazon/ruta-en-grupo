/**
 * Clientes HTTP de la API FastAPI.
 *
 * - La sesión viaja en una cookie httpOnly que pone FastAPI (ADR 0017): este código nunca ve el token.
 *   Como Next reescribe /api/* hacia FastAPI (next.config.ts), para el navegador es el mismo origen
 *   y `fetch` manda la cookie solo.
 * - Los errores llegan como application/problem+json con `code` estable.
 * - `apiTipada` usa los tipos generados del OpenAPI (`pnpm api:generar`): ruta, parámetros, cuerpo y
 *   respuesta quedan chequeados por TypeScript. `api`/`get`/`post`… son el cliente manual anterior;
 *   se van migrando módulo por módulo a medida que el backend declara sus `response_model`.
 */

import createClient from 'openapi-fetch';
import type { components, paths } from './esquema-api';

/** Modelos de la API tal como los publica FastAPI en OpenAPI. */
export type Esquemas = components['schemas'];

export const apiTipada = createClient<paths>({ baseUrl: '' });

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly errores: { campo: string; mensaje: string }[] = [],
    readonly extra: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

type Problema = Esquemas['Problema'];

function errorDeApi(status: number, p: Partial<Problema> | null): ApiError {
  if (status === 401 && typeof window !== 'undefined' &&
    ['SESSION_REPLACED', 'IDENTIDAD_SIN_SESION', 'IDENTIDAD_SESION_VENCIDA', 'IDENTIDAD_SESION_INVALIDA'].includes(p?.code ?? '')) {
    window.dispatchEvent(new CustomEvent('sesion-vencida', { detail: p?.code }));
  }
  return new ApiError(status, p?.code ?? 'ERROR', p?.title ?? 'No se pudo completar la acción', p?.errores ?? [], (p ?? {}) as Record<string, unknown>);
}

/**
 * Desenvuelve una llamada de `apiTipada`: devuelve los datos o lanza `ApiError`.
 *   const viajes = await datos(apiTipada.GET('/api/v1/viajes'));   // tipo: ViajeResumenSalida[]
 */
export async function datos<T>(llamada: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await llamada;
  if (!response.ok) throw errorDeApi(response.status, error as Partial<Problema> | null);
  return data as T;
}

export async function api<T = unknown>(metodo: string, ruta: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
  const r = await fetch(`/api/v1${ruta}`, {
    method: metodo,
    headers: { ...(body !== undefined ? { 'content-type': 'application/json' } : {}), ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const texto = await r.text();
  const cuerpo = texto ? JSON.parse(texto) : null;
  if (!r.ok) throw errorDeApi(r.status, cuerpo);
  return cuerpo as T;
}

export const get = <T>(ruta: string) => api<T>('GET', ruta);
export const post = <T>(ruta: string, body: unknown = {}, headers?: Record<string, string>) => api<T>('POST', ruta, body, headers);
export const put = <T>(ruta: string, body: unknown = {}) => api<T>('PUT', ruta, body);
export const patch = <T>(ruta: string, body: unknown = {}) => api<T>('PATCH', ruta, body);
export const del = <T>(ruta: string) => api<T>('DELETE', ruta);

export function mensajeDeError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.errores.length) return `${e.message}: ${e.errores.map((x) => `${x.campo || 'dato'} — ${x.mensaje}`).join('; ')}`;
    return e.message;
  }
  return 'No hay conexión con el servidor. Revisá tu conexión y probá de nuevo.';
}
