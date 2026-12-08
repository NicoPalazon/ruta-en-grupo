'use client';

import { useQuery } from '@tanstack/react-query';
import { FormEvent, useEffect, useState } from 'react';
import { get, post, put } from '../../shared/api';
import { duracion, fechaLarga, horaFin } from '../../shared/formato';
import { SelectorUbicacion } from '../../shared/selector-ubicacion';
import type { Actividad, ActividadPendiente, Advertencia, Decision, Itinerario as ItinerarioT, UbicacionDto } from '../../shared/tipos';
import { Aviso, Boton, Campo, Cargando, Hoja, Selector, useAccion, Vacio } from '../../shared/ui';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Reservas, PuntosEncuentro, EncuentroActividad } from './Logistica';
import './organizacion.css';
import { Comentarios } from '../decisiones/Decidir';
import { useViaje } from '../viajes/ViajeLayout';

/** El itinerario dibujado como un sendero: una línea, y cada actividad es una marca en el camino. */
export function Sendero({ actividades, destacada, acciones }: { actividades: Actividad[]; destacada?: string; acciones?: (a: Actividad, i: number) => React.ReactNode }) {
  const { nombre } = useViaje();
  return (
    <ol className="sendero">
      {actividades.map((a, i) => (
        <li key={a.id} id={`actividad-${a.id}`} className={`parada ${a.id === destacada ? 'parada-proxima' : ''} ${a.superposicionesPersonales.length ? 'parada-superpuesta' : ''}`}>
          <span className="parada-hora">
            {a.horaInicio}
            <small>{horaFin(a.horaInicio, a.duracionMin)}</small>
          </span>
          <span className="parada-marca" aria-hidden="true" />
          <div className="parada-cuerpo">
            <p className="parada-titulo">
              {a.titulo}
              {a.id === destacada && <span className="estado estado-propuesto">Lo próximo</span>}
            </p>
            <p className="parada-detalle">
              {duracion(a.duracionMin)}
              {a.ubicacion && (
                <>
                  {' en '}
                  <a href={`https://www.openstreetmap.org/directions?to=${a.ubicacion.latitud},${a.ubicacion.longitud}`} target="_blank" rel="noreferrer">
                    {a.ubicacion.nombre}
                  </a>
                </>
              )}
            </p>
            {a.superposicionesPersonales.length > 0 && <p className="parada-aviso" role="status">Se solapa con otra actividad de tu itinerario. Podés mantener ambas.</p>}
            {a.participantes.length > 0 && <p className="parada-detalle">Van: {a.participantes.map(nombre).join(', ')}</p>}
            {a.notas && <p className="parada-detalle">{a.notas}</p>}
            {acciones && <div className="parada-acciones">{acciones(a, i)}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function Itinerario() {
  const { viajeId } = useViaje();
  const v = useSearchParams().get('vista');
  const vista = v === 'reservas' || v === 'encuentros' ? v : 'agenda';
  const base = `/viajes/${viajeId}/itinerario`;
  return (
    <div className="organizacion">
      <nav className="seccion-vistas" aria-label="Vistas del itinerario">
        <Link href={base} aria-current={vista === 'agenda' ? 'page' : undefined}>
          Agenda
        </Link>
        <Link href={`${base}?vista=reservas`} aria-current={vista === 'reservas' ? 'page' : undefined}>
          Reservas
        </Link>
        <Link href={`${base}?vista=encuentros`} aria-current={vista === 'encuentros' ? 'page' : undefined}>
          Encuentros
        </Link>
      </nav>
      {vista === 'agenda' ? <Agenda /> : vista === 'reservas' ? <Reservas /> : <PuntosEncuentro />}
    </div>
  );
}

function ComentariosActividad({ id }: { id: string }) {
  const [abierto, setAbierto] = useState(false);
  return <details onToggle={e => setAbierto(e.currentTarget.open)}><summary>Comentarios</summary>
    {abierto && <Comentarios objetivoTipo="ACTIVIDAD" objetivoId={id} />}
  </details>;
}

function Agenda() {
  const { viajeId, viaje, esOrg } = useViaje();
  const it = useQuery({ queryKey: ['itinerario', viajeId], queryFn: () => get<ItinerarioT>(`/viajes/${viajeId}/itinerario`) });
  const solicitada = useSearchParams().get('actividad');
  const [vista, setVista] = useState<'personal' | 'grupo'>(solicitada ? 'grupo' : 'personal');
  useEffect(() => {
    if (solicitada && it.data) document.getElementById('actividad-' + solicitada)?.scrollIntoView();
  }, [solicitada, it.data]);
  const [agregando, setAgregando] = useState(false);
  const [reprogramando, setReprogramando] = useState<Actividad | ActividadPendiente | null>(null);
  const k = [['itinerario', viajeId], ['agenda', viajeId], ['mapa', viajeId], ['puntos-encuentro', viajeId]];
  const participar = useAccion((p: { id: string; va: boolean }) => put(`/viajes/${viajeId}/itinerario/actividades/${p.id}/participacion`, { va: p.va }), k);
  const cancelar = useAccion((id: string) => post(`/viajes/${viajeId}/itinerario/actividades/${id}/cancelar`), k);
  const visible = (a: Actividad | ActividadPendiente) => vista === 'grupo' || a.miParticipacion === 'CONFIRMADA';
  const dias = it.data?.dias.map((d) => ({ ...d, actividades: d.actividades.filter(visible) })).filter((d) => d.actividades.length) ?? [];
  const pendientes = it.data?.pendientes.filter(visible) ?? [];
  const acciones = (a: Actividad | ActividadPendiente) => <>
    <Boton variante="secundario" disabled={participar.isPending} onClick={() => participar.mutate({ id: a.id, va: a.miParticipacion !== 'CONFIRMADA' })}>
      {a.miParticipacion === 'CONFIRMADA' ? 'Me bajo' : 'Me sumo'}</Boton>
    <ComentariosActividad id={a.id} />
    {esOrg && <details className="actividad-menu"><summary>Administrar</summary><div className="acciones">
      <Boton variante="fantasma" onClick={() => setReprogramando(a)}>{a.fecha ? 'Cambiar horario' : 'Programar'}</Boton>
      <Boton variante="fantasma" onClick={() => confirm(`¿Cancelar «${a.titulo}» para todo el grupo?`) && cancelar.mutate(a.id)}>Cancelar actividad</Boton>
    </div></details>}
  </>;
  return <div>
    <div className="titulo-con-accion"><h2 className="solo-lector">Itinerario</h2>{esOrg && <Boton onClick={() => setAgregando(true)}>Agregar actividad</Boton>}</div>
    <nav className="seccion-vistas" aria-label="Participación en el itinerario"><button type="button" aria-pressed={vista === 'personal'} onClick={() => setVista('personal')}>Personal</button><button type="button" aria-pressed={vista === 'grupo'} onClick={() => setVista('grupo')}>Grupo</button></nav>
    <p className="tenue">{vista === 'personal' ? 'Tus actividades. Para volver a sumarte a otra, abrí Grupo.' : 'Todas las actividades del viaje. Cada persona elige en cuáles participa.'}</p>
    <Aviso error={it.error ?? participar.error ?? cancelar.error} />{it.isLoading && <Cargando />}
    {it.isError && <Boton variante="secundario" onClick={() => it.refetch()}>Reintentar</Boton>}
    {it.data && !dias.length && !pendientes.length && <Vacio titulo="Sin actividades"><p>{vista === 'personal' ? 'Consultá Grupo para sumarte a una actividad.' : 'Las actividades aprobadas aparecerán acá.'}</p></Vacio>}
    {!!pendientes.length && <section className="itinerario-pendientes"><h3>Por programar</h3><p className="tenue">Aprobadas y asignadas; falta definir día y horario.</p><ul className="lista">{pendientes.map((a) => <li key={a.id} className="fila"><div><strong>{a.titulo}</strong><p className="tenue">{a.participantes.length} participantes</p><div className="acciones">{acciones(a)}</div></div></li>)}</ul></section>}
    {dias.map((d) => <section key={d.id} className="dia"><h3 className="dia-titulo">{fechaLarga(d.fecha)}</h3><Sendero actividades={d.actividades} acciones={(a) => <>{acciones(a)}<EncuentroActividad actividad={a} /></>} /></section>)}
    <Hoja abierta={agregando} alCerrar={() => setAgregando(false)} titulo="Agregar actividad"><NuevaActividad alTerminar={() => setAgregando(false)} desde={viaje.fechaInicio} hasta={viaje.fechaFin} usadas={[...(it.data?.dias.flatMap((d) => d.actividades.map((a) => a.decisionId)) ?? []), ...(it.data?.pendientes.map((a) => a.decisionId) ?? [])]} /></Hoja>
    <Hoja abierta={!!reprogramando} alCerrar={() => setReprogramando(null)} titulo={reprogramando?.fecha ? 'Cambiar horario' : 'Programar actividad'}>{reprogramando && <Reprogramar key={reprogramando.id} actividad={reprogramando} alTerminar={() => setReprogramando(null)} />}</Hoja>
  </div>;
}

/** CU4: una decisión confirmada se convierte en actividad con día, hora y lugar. */
function NuevaActividad({ alTerminar, desde, hasta, usadas }: { alTerminar: () => void; desde: string | null; hasta: string | null; usadas: (string | null)[] }) {
  const { viajeId, viaje, esOrg } = useViaje();
  const [participantes, setParticipantes] = useState(viaje.miembros.map((m) => m.id));
  const decisiones = useQuery({ queryKey: ['decisiones', viajeId], queryFn: () => get<Decision[]>(`/viajes/${viajeId}/decisiones`) });
  const disponibles = decisiones.data?.filter((d) => d.estado === 'CONFIRMADA' && !usadas.includes(d.id) && d.propuesta && ['ACTIVIDAD', 'DESTINO', 'ALOJAMIENTO'].includes(d.propuesta.tipo)) ?? [];
  const [decisionId, setDecisionId] = useState('');
  const [titulo, setTitulo] = useState('');
  const [fecha, setFecha] = useState(desde ?? '');
  const [horaInicio, setHora] = useState('10:00');
  const [dur, setDur] = useState('90');
  const [ubicacion, setUbicacion] = useState<UbicacionDto | null>(null);
  const [advertencias, setAdvertencias] = useState<Advertencia[]>([]);
  const elegida = disponibles.find((d) => d.id === decisionId);

  const crear = useAccion(
    (b: Record<string, unknown>) => post<{ advertencias: Advertencia[] }>(`/viajes/${viajeId}/itinerario/actividades`, b),
    [['itinerario', viajeId], ['agenda', viajeId], ['mapa', viajeId]],
    (r) => (r.advertencias.length ? setAdvertencias(r.advertencias) : alTerminar()),
  );

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    crear.mutate({
      participanteIds: participantes,
      fecha,
      horaInicio,
      duracionMin: Number(dur),
      decisionId: decisionId || null,
      titulo: titulo || undefined,
      ubicacion: ubicacion ?? undefined,
    });
  };

  if (advertencias.length)
    return (
      <div className="pila">
        <Aviso tipo="atencion" error={`La actividad quedó agendada. ${advertencias.map((a) => a.mensaje).join(' ')}`} />
        <Boton onClick={alTerminar}>Entendido</Boton>
      </div>
    );

  return (
    <form className="pila" onSubmit={enviar}>
      <Selector etiqueta="A partir de una decisión del grupo" value={decisionId} onChange={(e) => setDecisionId(e.target.value)}>
        <option value="">Ninguna, es una actividad nueva</option>
        {disponibles.map((d) => (
          <option key={d.id} value={d.id}>
            {d.propuesta?.titulo}
          </option>
        ))}
      </Selector>
      <Campo etiqueta="Título" placeholder={elegida?.propuesta?.titulo ?? 'Ej.: Cena en el centro'} required={!decisionId} value={titulo} onChange={(e) => setTitulo(e.target.value)} />
      <div className="tres-columnas">
        <Campo etiqueta="Día" type="date" required min={desde ?? undefined} max={hasta ?? undefined} value={fecha} onChange={(e) => setFecha(e.target.value)} />
        <Campo etiqueta="Hora" type="time" required value={horaInicio} onChange={(e) => setHora(e.target.value)} />
        <Campo etiqueta="Duración (min)" type="number" min={5} step={5} required value={dur} onChange={(e) => setDur(e.target.value)} />
      </div>
      {elegida?.propuesta?.ubicacion && !ubicacion ? (
        <p className="ayuda">Se ubica en {elegida.propuesta.ubicacion.nombre}, el lugar de la propuesta.</p>
      ) : (
        <SelectorUbicacion viajeId={viajeId} puedeEditar={esOrg} valor={ubicacion} alCambiar={setUbicacion} />
      )}
      <fieldset className="participantes-selector"><legend>Participantes · {participantes.length} de {viaje.miembros.length}</legend>
        <Boton type="button" variante="secundario" onClick={() => setParticipantes(viaje.miembros.map((m) => m.id))}>Todos</Boton>
        {viaje.miembros.map((m) => <label key={m.id}><input type="checkbox" checked={participantes.includes(m.id)} onChange={() => setParticipantes((s) => s.includes(m.id) ? s.filter((id) => id !== m.id) : [...s, m.id])} />{m.nombre}</label>)}
      </fieldset>
      <Aviso error={crear.error} />
      <Boton type="submit" disabled={crear.isPending || !participantes.length}>
        Agregar al itinerario
      </Boton>
    </form>
  );
}

function Reprogramar({ actividad, alTerminar }: { actividad: Actividad | ActividadPendiente; alTerminar: () => void }) {
  const { viajeId, viaje } = useViaje();
  const [fecha, setFecha] = useState(actividad.fecha ?? viaje.fechaInicio ?? '');
  const [hora, setHora] = useState(actividad.horaInicio ?? '10:00');
  const [dur, setDur] = useState(String(actividad.duracionMin ?? 60));
  const [aviso, setAviso] = useState<string | null>(null);
  const guardar = useAccion(
    () => put<{ advertencias: Advertencia[] }>(`/viajes/${viajeId}/itinerario/actividades/${actividad.id}/horario`, { fecha, horaInicio: hora, duracionMin: Number(dur) }),
    [['itinerario', viajeId], ['agenda', viajeId], ['mapa', viajeId]],
    (r) => (r.advertencias.length ? setAviso(r.advertencias.map((a) => a.mensaje).join(' ')) : alTerminar()),
  );
  return (
    <form
      className="pila"
      onSubmit={(e) => {
        e.preventDefault();
        guardar.mutate(undefined);
      }}
    >
      <p>{actividad.titulo}</p>
      <div className="tres-columnas">
        <Campo etiqueta="Día" type="date" min={viaje.fechaInicio ?? undefined} max={viaje.fechaFin ?? undefined} value={fecha} onChange={(e) => setFecha(e.target.value)} />
        <Campo etiqueta="Hora" type="time" value={hora} onChange={(e) => setHora(e.target.value)} />
        <Campo etiqueta="Duración (min)" type="number" min={5} step={5} value={dur} onChange={(e) => setDur(e.target.value)} />
      </div>
      <Aviso error={guardar.error} />
      {aviso && <Aviso tipo="atencion" error={`Guardado. ${aviso}`} />}
      <Boton type="submit" disabled={guardar.isPending}>
        Guardar horario
      </Boton>
    </form>
  );
}
