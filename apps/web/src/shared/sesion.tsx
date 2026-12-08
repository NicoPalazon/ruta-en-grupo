'use client';

import { useQueryClient } from '@tanstack/react-query';
import { usePathname, useRouter } from 'next/navigation';
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react';
import { ApiError, apiTipada, datos } from './api';
import { conexionUbicaciones } from './tiempo-real';
import type { Usuario } from './tipos';

interface Ctx {
  usuario: Usuario | null;
  cargando: boolean;
  reemplazada: boolean;
  ingresar(email: string, password: string, recordar: boolean): Promise<void>;
  activar(): Promise<void>;
  confirmarCambio(): Promise<void>;
  cancelarCambio(): Promise<void>;
  registrarse(nombre: string, email: string, password: string, recordar: boolean): Promise<void>;
  actualizarPerfil(nombre: string): Promise<void>;
  /** Cierra la sesión en el servidor y navega a `destino` (por defecto /ingresar). Si falla, lanza y la sesión sigue abierta. */
  salir(destino?: string, olvidar?: boolean): Promise<void>;
}

const SesionCtx = createContext<Ctx | null>(null);

export function SesionProvider({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null);
  const [reemplazada, setReemplazada] = useState(false);
  // Arranca en `cargando` también en el servidor: la sesión vive en el navegador (evita desajustes de hidratación).
  const [cargando, setCargando] = useState(true);
  const qc = useQueryClient();

  const router = useRouter();

  useEffect(() => {
    // La cookie es httpOnly: no se puede mirar desde JS si existe; se le pregunta a la API quién soy.
    // Solo un 401 significa "no hay sesión". Si la API no responde (red, 5xx), no se da al usuario por
    // deslogueado: se reintenta y la sesión sigue "cargando" (antes quedaba el avatar en "U").
    let vigente = true;
    let espera: ReturnType<typeof setTimeout> | undefined;
    const consultar = () =>
      datos(apiTipada.GET('/api/v1/auth/yo'))
        .then((u) => {
          if (!vigente) return;
          setUsuario(u);
          setCargando(false);
        })
        .catch((e) => {
          if (!vigente) return;
          if (e instanceof ApiError && e.status === 401) {
            setUsuario(null);
            setCargando(false);
          } else {
            espera = setTimeout(consultar, 3_000);
          }
        });
    void consultar();
    return () => {
      vigente = false;
      clearTimeout(espera);
    };
  }, []);

  useEffect(() => {
    const vencida = (evento: Event) => {
      if ((evento as CustomEvent).detail === 'SESSION_REPLACED') setReemplazada(true);
      setUsuario(null);
      conexionUbicaciones.cerrar();
      qc.clear();
    };
    window.addEventListener('sesion-vencida', vencida);
    return () => window.removeEventListener('sesion-vencida', vencida);
  }, [qc]);

  const usuarioId = usuario?.id;
  useEffect(() => {
    if (!usuarioId) return;
    const abortar = new AbortController();
    let consultando = false;
    const comprobar = async () => {
      if (document.visibilityState !== 'visible' || consultando) return;
      consultando = true;
      try {
        const estado = await datos(apiTipada.GET('/api/v1/auth/estado', { signal: abortar.signal }));
        if (!abortar.signal.aborted && estado.sesion !== 'activa') {
          window.dispatchEvent(new CustomEvent('sesion-vencida', {
            detail: estado.sesion === 'reemplazada' ? 'SESSION_REPLACED' : undefined,
          }));
        }
      } catch {
        // Una falla de red conserva la pantalla y se comprueba en el siguiente intento.
      } finally {
        consultando = false;
      }
    };
    const intervalo = setInterval(comprobar, 30_000);
    document.addEventListener('visibilitychange', comprobar);
    return () => {
      abortar.abort();
      clearInterval(intervalo);
      document.removeEventListener('visibilitychange', comprobar);
    };
  }, [usuarioId]);

  // FastAPI ya dejó la cookie de sesión en la respuesta; acá solo se guarda quién es.
  const aplicar = useCallback((r: { usuario: Usuario }) => {
    setUsuario(r.usuario);
    setReemplazada(false);
  }, []);

  const valor: Ctx = {
    usuario,
    cargando,
    reemplazada,
    ingresar: async (email, password, recordar) =>
      aplicar(await datos(apiTipada.POST('/api/v1/auth/login', { body: { email, password, recordar } }))),
    activar: async () => aplicar(await datos(apiTipada.POST('/api/v1/auth/activar'))),
    confirmarCambio: async () => aplicar(await datos(apiTipada.POST('/api/v1/auth/confirmar-cambio'))),
    cancelarCambio: async () => { await datos(apiTipada.POST('/api/v1/auth/cancelar-cambio')); },
    registrarse: async (nombre, email, password, recordar) =>
      aplicar(await datos(apiTipada.POST('/api/v1/auth/registro', { body: { nombre, email, password, recordar } }))),
    actualizarPerfil: async (nombre) => {
      aplicar(await datos(apiTipada.PUT('/api/v1/auth/yo', { body: { nombre } })));
      await Promise.all([qc.invalidateQueries({ queryKey: ['viaje'] }), qc.invalidateQueries({ queryKey: ['viajes'] })]);
    },
    salir: async (destino = '/ingresar', olvidar = false) => {
      // La cookie httpOnly solo la puede borrar el servidor. Si no confirma, la sesión NO se da por
      // cerrada: `datos` lanza (ApiError o error de red) y quien llamó muestra el aviso (WEB-03).
      await datos(apiTipada.POST('/api/v1/auth/salir', { body: { olvidar } }));
      conexionUbicaciones.cerrar();
      setReemplazada(false);
      setUsuario(null);
      qc.clear();
      // Lo renderizado por un Server Component (Mis viajes) no está en la caché de React Query:
      // se navega fuera y `refresh()` descarta la caché del router de Next.
      router.replace(destino);
      router.refresh();
    },
  };
  return <SesionCtx.Provider value={valor}>{children}</SesionCtx.Provider>;
}

export function useSesion() {
  const c = useContext(SesionCtx);
  if (!c) throw new Error('useSesion fuera de SesionProvider');
  return c;
}

/** Envuelve las rutas privadas: sin sesión, manda a /ingresar y vuelve después. */
export function RequiereSesion({ children }: { children: ReactNode }) {
  const { usuario, cargando } = useSesion();
  const router = useRouter();
  const ruta = usePathname();
  useEffect(() => {
    if (!cargando && !usuario) router.replace(`/ingresar?volver=${encodeURIComponent(ruta)}`);
  }, [cargando, usuario, router, ruta]);
  if (cargando || !usuario) return <p className="cargando">Abriendo tu sesión…</p>;
  return <>{children}</>;
}
