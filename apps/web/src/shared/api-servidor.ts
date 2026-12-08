/**
 * Cliente de la API para **Server Components** (corre en el servidor de Next, nunca en el navegador).
 *
 * Usa el mismo contrato tipado que el cliente del navegador (`esquema-api.d.ts`, ADR 0018), pero:
 * - va directo a FastAPI (`API_URL`, en Docker `http://api:8000`), sin pasar por el rewrite;
 * - reenvía a mano la cookie `sesion`: en el servidor no hay navegador que la mande sola;
 * - si no hay sesión o FastAPI responde 401, redirige a /ingresar antes de renderizar.
 * Cualquier otro error se lanza y lo muestra el `error.tsx` del segmento.
 */
import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import createClient from 'openapi-fetch';
import type { paths } from './esquema-api';

const API_URL = process.env.API_URL ?? 'http://localhost:8000';

export async function apiDelServidor(volver: string) {
  const recibidas = await cookies();
  const sesion = recibidas.getAll().filter(({ name }) => name === '__Host-sesion' || name === 'sesion');
  if (!sesion.length) redirect(`/ingresar?volver=${encodeURIComponent(volver)}`);
  // `no-store`: son datos de una persona; no se guardan en la caché de Next.
  const api = createClient<paths>({ baseUrl: API_URL, headers: { cookie: sesion.map(({ name, value }) => `${name}=${value}`).join('; ') }, cache: 'no-store' });

  /** Devuelve los datos o corta: 401 → /ingresar; otro error → `error.tsx`. */
  async function datos<T>(llamada: Promise<{ data?: T; response: Response }>): Promise<T> {
    const { data, response } = await llamada;
    if (response.status === 401) redirect(`/ingresar?volver=${encodeURIComponent(volver)}`);
    if (!response.ok) throw new Error(`La API respondió ${response.status} en ${new URL(response.url).pathname}`);
    return data as T;
  }

  return { api, datos };
}
