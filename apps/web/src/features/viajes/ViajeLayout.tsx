'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { CalendarDays, ListChecks, LayoutDashboard, Map as MapIcon, Users, Vote, Wallet } from 'lucide-react';
import { usePathname, useRouter } from 'next/navigation';
import { createContext, ReactNode, useContext, useMemo } from 'react';
import { get, mensajeDeError, post } from '../../shared/api';
import { iniciales, rangoFechas } from '../../shared/formato';
import { useUbicacionGps } from '../../shared/ubicacion-gps';
import { useSesion } from '../../shared/sesion';
import { BotonModo, Dock, Isla, Marca, MenuCuenta, TituloSeccion } from '../../shared/marca';
import type { Miembro, ViajeDetalle, ViajeResumen } from '../../shared/tipos';
import { Aviso, Avatar, Cargando, useAccion } from '../../shared/ui';
import './viaje-shell.css';

interface CtxViaje {
  viaje: ViajeDetalle;
  viajeId: string;
  esOrg: boolean;
  yoId: string;
  nombre: (miembroId: string) => string;
  miembros: Miembro[];
  ubicacion: { compartiendo: boolean; bajaPendiente: boolean; error: string | null; cambiar: (activar: boolean) => Promise<void> };
}

const Ctx = createContext<CtxViaje | null>(null);
export const useViaje = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error('useViaje fuera de ViajeLayout');
  return c;
};

/** `palabra` es el título gigante de cada sección («gastos.»); el dock usa `texto`. */
const SECCIONES = [
  { a: '', texto: 'Hoy', palabra: 'hoy', icono: LayoutDashboard },
  { a: 'decidir', texto: 'Decidir', palabra: 'decisiones', icono: Vote },
  { a: 'itinerario', texto: 'Itinerario', palabra: 'itinerario', icono: CalendarDays },
  { a: 'tareas', texto: 'Tareas', palabra: 'tareas', icono: ListChecks },
  { a: 'gastos', texto: 'Gastos', palabra: 'gastos', icono: Wallet },
  { a: 'mapa', texto: 'Mapa', palabra: 'mapa', icono: MapIcon },
  { a: 'grupo', texto: 'Grupo', palabra: 'grupo', icono: Users },
];

/**
 * Cada viaje es un espacio de trabajo (idea de Slack) sin barra lateral:
 * arriba la isla con el viaje y lo que pasa ahora, abajo el dock con las secciones.
 */
export function ViajeLayout({ viajeId, children }: { viajeId: string; children: ReactNode }) {
  const ruta = usePathname();
  const { usuario, salir } = useSesion();
  const q = useQuery({ queryKey: ['viaje', viajeId], queryFn: () => get<ViajeDetalle>(`/viajes/${viajeId}`) });
  const gps = useUbicacionGps();

  const valor = useMemo<CtxViaje | null>(() => {
    if (!q.data) return null;
    const porId = new Map(q.data.miembros.map((m) => [m.id, m.nombre]));
    return {
      viaje: q.data,
      viajeId,
      esOrg: q.data.yo.esOrganizador,
      yoId: q.data.yo.miembroId,
      nombre: (id) => (id === q.data!.yo.miembroId ? 'Vos' : (porId.get(id) ?? 'Ex integrante')),
      miembros: q.data.miembros,
      ubicacion: {
        compartiendo: q.data.yo.compartiendoUbicacion && !gps.bajas.includes(viajeId),
        bajaPendiente: gps.bajas.includes(viajeId),
        error: q.data.yo.compartiendoUbicacion ? gps.error : null,
        cambiar: (activar) => gps.cambiar(viajeId, activar),
      },
    };
  }, [q.data, viajeId, gps]);

  if (q.isLoading) return <Cargando texto="Abriendo el viaje" />;
  if (q.error || !valor)
    return (
      <main className="contenido">
        <Aviso error={q.error ?? 'No encontramos este viaje.'} />
        <Link href="/">Volver a tus viajes</Link>
      </main>
    );

  const v = valor.viaje;
  const base = `/viajes/${viajeId}`;
  const items = SECCIONES.map((s) => {
    const href = `${base}${s.a ? `/${s.a}` : ''}`;
    return { ...s, href, activo: href === ruta };
  });
  const actual = items.find((s) => s.activo);
  const esMapa = actual?.a === 'mapa';
  const fechas = rangoFechas(v.fechaInicio, v.fechaFin);

  return (
    <Ctx.Provider value={valor}>
      <div className="viaje-shell">
        <a className="viaje-saltar" href="#contenido-viaje">
          Saltar al contenido
        </a>
        <header className="barra-v2">
          <Marca />
          <div className="barra-v2-derecha">
            <BotonModo />
            <MenuCuenta iniciales={iniciales(usuario?.nombre ?? 'Usuario')} nombre={usuario?.nombre ?? 'Tu cuenta'}>
              <Link href="/">Tus viajes</Link>
              <Link href="/perfil">Perfil</Link>
              <button type="button" onClick={() => salir().catch((e) => window.alert(`No se pudo cerrar la sesión. ${mensajeDeError(e)}`))}>
                Cerrar sesión
              </button>
            </MenuCuenta>
          </div>
        </header>

        <Isla
          etiqueta={`Viaje ${v.nombre}: ver detalles y cambiar de viaje`}
          resumen={
            <>
              <span className="isla-ficha" aria-hidden="true">{iniciales(v.nombre)}</span>
              <span className="isla-nombre">{v.nombre}</span>
              {v.estado === 'FINALIZADO' && <span className="isla-vivo" data-conectado="false">archivado</span>}
              {valor.ubicacion.compartiendo && <span className="isla-vivo" data-conectado={false}>ubicación compartida</span>}
            </>
          }
        >
          <ContenidoIsla />
        </Isla>

        <main className={`viaje-contenido ${esMapa ? 'viaje-contenido-mapa' : ''}`} id="contenido-viaje" tabIndex={-1}>
          {valor.ubicacion.bajaPendiente && !esMapa &&
            <p className="aviso aviso-atencion" role="status">Baja pendiente. La última ubicación sigue visible hasta que el servidor confirme.</p>}
          {v.estado === 'FINALIZADO' && <p role="status" className="aviso aviso-atencion">Viaje archivado · Solo lectura</p>}
          {actual && !esMapa && (
            <TituloSeccion etiqueta={`${v.nombre}${fechas ? ` · ${fechas}` : ''}`} palabra={actual.palabra}>
              <span className="viaje-integrantes" aria-label={`${v.miembros.length} integrantes`}>
                {v.miembros.slice(0, 4).map((m) => (
                  <Avatar key={m.id} nombre={m.nombre} tam={30} />
                ))}
                {v.miembros.length > 4 && <span className="viaje-integrantes-mas">+{v.miembros.length - 4}</span>}
              </span>
            </TituloSeccion>
          )}
          <fieldset disabled={v.estado === 'FINALIZADO'} className="viaje-fieldset">
            {children}
          </fieldset>
        </main>

        <Dock etiqueta="Secciones del viaje" items={items.map(({ href, texto, icono, activo }) => ({ href, texto, icono, activo }))} />
      </div>
    </Ctx.Provider>
  );
}

/** Lo que se ve al expandir la isla: el viaje, sus acciones y el cambio rápido a otro viaje. */
function ContenidoIsla() {
  const { viajeId, viaje, esOrg } = useViaje();
  const router = useRouter();
  const viajes = useQuery({ queryKey: ['viajes'], queryFn: () => get<ViajeResumen[]>('/viajes') });
  const finalizar = useAccion(() => post(`/viajes/${viajeId}/finalizar`), [['viaje', viajeId], ['viajes']]);
  const abandonar = useAccion(() => post(`/viajes/${viajeId}/abandonar`), [['viajes']], () => router.push('/'));
  const activo = viaje.estado === 'ACTIVO';
  const otros = viajes.data?.filter((x) => x.id !== viajeId && x.estado === 'ACTIVO') ?? [];
  return (
    <>
      <span className="isla-seccion">ESTE VIAJE</span>
      <span className="isla-fila" role="presentation">
        {rangoFechas(viaje.fechaInicio, viaje.fechaFin) || 'Sin fechas'}
        <small>
          {viaje.miembros.length} personas
        </small>
      </span>
      {esOrg && activo && (
        <button
          type="button"
          className="isla-fila"
          disabled={finalizar.isPending}
          onClick={() => {
            if (confirm('¿Archivar el viaje? Deben estar saldadas todas las deudas. Quedará disponible en modo consulta.')) finalizar.mutate(undefined);
          }}
        >
          Archivar viaje
        </button>
      )}
      {esOrg && activo && (
        <Link className="isla-fila" href={`/viajes/${viajeId}/grupo`}>
          Transferir organización
        </Link>
      )}
      <button
        type="button"
        className="isla-fila"
        disabled={esOrg || !activo || abandonar.isPending}
        title={esOrg ? 'Antes de salir, transferí la organización' : undefined}
        onClick={() => confirm('¿Salir de este viaje?') && abandonar.mutate(undefined)}
      >
        Salir del viaje
      </button>
      <Aviso error={finalizar.error ?? abandonar.error} />
      <span className="isla-seccion">TUS VIAJES</span>
      {otros.map((x) => (
        <Link key={x.id} className="isla-fila" href={`/viajes/${x.id}`}>
          {x.nombre}
          <small>{x.cantidadMiembros} personas</small>
        </Link>
      ))}
      <Link className="isla-fila" href="/">
        Ver todos
        <small>→</small>
      </Link>
    </>
  );
}
