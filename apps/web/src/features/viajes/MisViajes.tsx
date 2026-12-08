'use client';

import { useQuery } from '@tanstack/react-query';
import { FormEvent, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowUpRight, Compass } from 'lucide-react';
import { get, post } from '../../shared/api';
import { hoyEn, rangoFechas } from '../../shared/formato';
import { useMonedas } from '../../shared/catalogos';
import { CuentaLayout } from '../auth/CuentaLayout';
import { TituloSeccion } from '../../shared/marca';
import type { Actividad, ViajeDetalle, ViajeResumen } from '../../shared/tipos';
import { BuscadorLugarMapa, etiquetaLugar, type LugarMapa } from './BuscadorLugarMapa';

import { Aviso, Boton, Campo, Cargando, Estado, Hoja, Selector, useAccion, Vacio } from '../../shared/ui';

/**
 * Los datos iniciales llegan del Server Component (`app/(inicio)/page.tsx`) ya en el HTML.
 * `initialData` evita volver a pedirlos al montar; React Query los refresca después
 * (al crear un viaje, al volver a la pestaña) como en el resto de la app.
 */
export function MisViajes({ viajesIniciales }: { viajesIniciales: ViajeResumen[] }) {
  const viajes = useQuery({ queryKey: ['viajes'], queryFn: () => get<ViajeResumen[]>('/viajes'), initialData: viajesIniciales });
  const [creando, setCreando] = useState(false);

  const activos = viajes.data?.filter((v) => v.estado === 'ACTIVO') ?? [];
  const anteriores = viajes.data?.filter((v) => v.estado !== 'ACTIVO') ?? [];

  return (
    <CuentaLayout>
        <TituloSeccion etiqueta={`${activos.length} ${activos.length === 1 ? 'viaje activo' : 'viajes activos'}`} palabra="viajes" bajada="Organizá el próximo o seguí con tu grupo.">
          <Boton onClick={() => setCreando(true)}>Crear viaje</Boton>
        </TituloSeccion>

        {viajes.isLoading && <Cargando />}
        <Aviso error={viajes.error} />
        {viajes.data && viajes.data.length === 0 && (
          <section className="cuenta-vacio"><Compass size={32} aria-hidden="true" /><Vacio titulo="Todavía no tenés viajes">
            <p>Creá uno e invitá a tu grupo con un enlace. Desde ahí proponen lugares, votan y dividen gastos.</p>
          </Vacio></section>
        )}

        {activos.length > 0 && (
          <ul className="cuenta-viajes">
            {activos.map((v) => (
              <li key={v.id}>
                <Link href={`/viajes/${v.id}`} className="cuenta-viaje">
                  <span className="cuenta-icono" aria-hidden="true" />
                  <div className="cuenta-viaje-datos"><h2>{v.nombre}</h2>
                  <span>{rangoFechas(v.fechaInicio, v.fechaFin)}</span>
                  <span>
                    {v.cantidadMiembros} {v.cantidadMiembros === 1 ? 'persona' : 'personas'}
                  </span></div>
                  <span className="cuenta-rol">{v.miRol === 'ORGANIZADOR' ? 'Organizador' : 'Integrante'}</span>
                  <ArrowUpRight size={20} aria-hidden="true" />
                </Link>
                <AgendaPersonalDeHoy viaje={v} />
              </li>
            ))}
          </ul>
        )}
        {anteriores.length > 0 && (
          <section className="seccion">
            <h2>Archivados</h2>
            <ul className="lista">
              {anteriores.map((v) => (
                <li key={v.id} className="fila fila-cerrado">
                  <Link href={`/viajes/${v.id}`} className="fila-titulo">
                    {v.nombre}
                  </Link>
                  <Estado tono="cerrado">Archivado</Estado>
                </li>
              ))}
            </ul>
          </section>
        )}
      <Hoja abierta={creando} alCerrar={() => setCreando(false)} titulo="Nuevo viaje">
        <CrearViaje />
      </Hoja>
    </CuentaLayout>
  );
}

function AgendaPersonalDeHoy({ viaje }: { viaje: ViajeResumen }) {
  const fecha = hoyEn(viaje.zonaHoraria);
  const agenda = useQuery({
    queryKey: ['agenda', viaje.id, fecha],
    queryFn: () => get<{ actividades: Actividad[] }>(`/viajes/${viaje.id}/itinerario/agenda?fecha=${fecha}`),
  });
  if (agenda.isError) return <Aviso error={agenda.error} />;
  if (agenda.isPending) return <small>Consultando tu agenda…</small>;
  const personales = agenda.data.actividades.filter(a => a.miParticipacion === 'CONFIRMADA');
  return <div><strong>Hoy</strong>{personales.length ? <ul>{personales.map(a =>
    <li key={a.id}><Link href={`/viajes/${viaje.id}/itinerario?actividad=${a.id}#actividad-${a.id}`}>{a.horaInicio} · {a.titulo}</Link></li>
  )}</ul> : <p>Sin actividades personales hoy.</p>}</div>;
}

function CrearViaje() {
  const monedas = useMonedas();
  const router = useRouter();
  const navegar = (r: string) => router.push(r);
  const [f, setF] = useState({ nombre: '', descripcion: '', fechaInicio: '', fechaFin: '', monedaBase: 'ARS' });
  const [textoLugar, setTextoLugar] = useState('');
  const [lugar, setLugar] = useState<LugarMapa | null>(null);
  const lugarSinElegir = Boolean(textoLugar.trim() && !lugar);
  const crear = useAccion((b: typeof f & { lugarInicialMapaId: number | null }) => post<ViajeDetalle>('/viajes', {
    ...b,
    fechaInicio: b.fechaInicio || null,
    fechaFin: b.fechaFin || null,
    descripcion: b.descripcion || null,
  }), [['viajes']], (v) => navegar(`/viajes/${v.id}/grupo`));
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (!lugarSinElegir) crear.mutate({ ...f, lugarInicialMapaId: lugar?.id ?? null });
  };
  return (
    <form className="pila" onSubmit={enviar}>
      <Campo etiqueta="Nombre del viaje" placeholder="Ej.: Bariloche con los del secundario" required value={f.nombre} onChange={(e) => setF({ ...f, nombre: e.target.value })} />
      <BuscadorLugarMapa texto={textoLugar} elegido={lugar} alEscribir={(valor) => {
        setTextoLugar(valor);
        setLugar(null);
      }} alElegir={(elegido) => {
        setLugar(elegido);
        setTextoLugar(etiquetaLugar(elegido));
      }} />
      <div className="dos-columnas">
        <Campo etiqueta="Desde" type="date" value={f.fechaInicio} onChange={(e) => setF({ ...f, fechaInicio: e.target.value })} />
        <Campo etiqueta="Hasta" type="date" min={f.fechaInicio || undefined} value={f.fechaFin} onChange={(e) => setF({ ...f, fechaFin: e.target.value })} />
      </div>
      <small className="ayuda">Si todavía no saben las fechas, déjenlas vacías y vótenlas después.</small>
      <Selector etiqueta="Moneda de los gastos" value={f.monedaBase} onChange={(e) => setF({ ...f, monedaBase: e.target.value })}>
        {monedas.data?.map((m) => <option key={m.codigo} value={m.codigo}>{m.nombre} ({m.codigo})</option>)}
      </Selector>
      <Aviso error={crear.error ?? monedas.error} />
      <Boton type="submit" disabled={crear.isPending || monedas.isPending || monedas.isError || lugarSinElegir}>
        Crear viaje
      </Boton>
    </form>
  );
}
