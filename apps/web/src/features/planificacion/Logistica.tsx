'use client';

import { useQuery } from '@tanstack/react-query';
import { FormEvent, useState } from 'react';
import { del, get, post, put } from '../../shared/api';
import { aCentavos, dinero, fechaCorta } from '../../shared/formato';
import { SelectorUbicacion } from '../../shared/selector-ubicacion';
import type { Actividad, Itinerario, PuntoEncuentro, Reserva, UbicacionDto } from '../../shared/tipos';
import { Aviso, Boton, Campo, Cargando, Estado, Hoja, Selector, useAccion } from '../../shared/ui';
import { useViaje } from '../viajes/ViajeLayout';
import './organizacion.css';

const TIPO_RESERVA: Record<string, string> = {
  VUELO: 'Vuelo',
  ALOJAMIENTO: 'Alojamiento',
  ENTRADA: 'Entradas',
  TRANSPORTE: 'Transporte',
  OTRO: 'Otra',
};

export function Reservas() {
  const { viajeId, esOrg, viaje } = useViaje();
  const q = useQuery({
    queryKey: ['reservas', viajeId],
    queryFn: () => get<Reserva[]>(`/viajes/${viajeId}/reservas`),
  });
  const [creando, setCreando] = useState(false);
  const cambiar = useAccion(
    (p: { id: string; accion: string }) => post(`/viajes/${viajeId}/reservas/${p.id}/${p.accion}`),
    [
      ['reservas', viajeId],
    ],
  );
  return (
    <section className="seccion">
      <div className="titulo-con-accion">
        <h2>Reservas</h2>
        {esOrg && (
          <Boton variante="secundario" onClick={() => setCreando(true)}>
            Registrar reserva
          </Boton>
        )}
      </div>
      {q.isPending && <Cargando texto="Consultando reservas" />}
      <Aviso error={q.error} />
      {q.isError && (
        <Boton variante="secundario" onClick={() => q.refetch()}>
          Reintentar reservas
        </Boton>
      )}
      {q.data?.length === 0 && <p className="tenue">Vuelos, alojamiento y entradas, con su código y comprobante.</p>}
      <ul className="lista">
        {q.data?.map((r) => (
          <li
            key={r.id}
            className={`fila ${r.estado === 'CONFIRMADA' ? 'fila-confirmado' : r.estado === 'CANCELADA' ? 'fila-cerrado' : 'fila-propuesto'}`}
          >
            <span className="fila-titulo">
              <span>
                {TIPO_RESERVA[r.tipo]}: {r.proveedor}
              </span>
              <small>
                {r.codigoReserva ? `Código ${r.codigoReserva}, ` : ''}
                {fechaCorta(r.fechaReserva)}
                {r.comprobanteUrl && (
                  <>
                    {', '}
                    <a href={r.comprobanteUrl} target="_blank" rel="noreferrer">
                      comprobante
                    </a>
                  </>
                )}
              </small>
            </span>
            <span className="fila-dato monto">{dinero(r.importe, r.moneda)}</span>
            {esOrg && r.estado === 'PENDIENTE' ? (
              <Boton variante="fantasma" onClick={() => cambiar.mutate({ id: r.id, accion: 'confirmar' })}>
                Confirmar
              </Boton>
            ) : (
              <Estado tono={r.estado === 'CONFIRMADA' ? 'confirmado' : r.estado === 'CANCELADA' ? 'cerrado' : 'propuesto'}>
                {r.estado === 'CONFIRMADA' ? 'Confirmada' : r.estado === 'CANCELADA' ? 'Cancelada' : 'Pendiente'}
              </Estado>
            )}
          </li>
        ))}
      </ul>
      <Aviso error={cambiar.error} />
      <Hoja abierta={creando} alCerrar={() => setCreando(false)} titulo="Registrar reserva">
        <NuevaReserva moneda={viaje.monedaBase} alTerminar={() => setCreando(false)} />
      </Hoja>
    </section>
  );
}

function NuevaReserva({ moneda, alTerminar }: { moneda: string; alTerminar: () => void }) {
  const { viajeId } = useViaje();
  const [f, setF] = useState({
    tipo: 'ALOJAMIENTO',
    proveedor: '',
    codigoReserva: '',
    fechaReserva: new Date().toISOString().slice(0, 10),
    importe: '',
    comprobanteUrl: '',
  });
  const [err, setErr] = useState<string | null>(null);
  const crear = useAccion((b: unknown) => post(`/viajes/${viajeId}/reservas`, b), [['reservas', viajeId]], alTerminar);
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const importe = aCentavos(f.importe);
    if (importe == null) return setErr('El importe no es un número válido.');
    crear.mutate({
      ...f,
      importe,
      moneda,
      codigoReserva: f.codigoReserva || null,
      comprobanteUrl: f.comprobanteUrl || null,
    });
  };
  return (
    <form className="pila" onSubmit={enviar}>
      <div className="dos-columnas">
        <Selector etiqueta="Tipo" value={f.tipo} onChange={(e) => setF({ ...f, tipo: e.target.value })}>
          {Object.entries(TIPO_RESERVA).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Selector>
        <Campo
          etiqueta="Proveedor"
          required
          placeholder="Ej.: Aerolíneas Argentinas"
          value={f.proveedor}
          onChange={(e) => setF({ ...f, proveedor: e.target.value })}
        />
      </div>
      <div className="tres-columnas">
        <Campo etiqueta="Código" value={f.codigoReserva} onChange={(e) => setF({ ...f, codigoReserva: e.target.value })} />
        <Campo
          etiqueta="Fecha"
          type="date"
          required
          value={f.fechaReserva}
          onChange={(e) => setF({ ...f, fechaReserva: e.target.value })}
        />
        <Campo
          etiqueta={`Importe (${moneda})`}
          inputMode="decimal"
          required
          value={f.importe}
          onChange={(e) => setF({ ...f, importe: e.target.value })}
        />
      </div>
      <Campo
        etiqueta="Enlace al comprobante"
        type="url"
        placeholder="https://"
        value={f.comprobanteUrl}
        onChange={(e) => setF({ ...f, comprobanteUrl: e.target.value })}
      />
      <Aviso error={err ?? crear.error} />
      <Boton type="submit" disabled={crear.isPending}>
        Registrar reserva
      </Boton>
    </form>
  );
}

/** Resumen por actividad. Los encuentros se crean y editan dentro de la agenda. */
export function PuntosEncuentro() {
  const { viajeId } = useViaje();
  const q = useQuery({ queryKey: ['puntos', viajeId], queryFn: () => get<PuntoEncuentro[]>(`/viajes/${viajeId}/puntos-encuentro`) });
  const it = useQuery({ queryKey: ['itinerario', viajeId], queryFn: () => get<Itinerario>(`/viajes/${viajeId}/itinerario`) });
  const actividades = new Map(it.data?.dias.flatMap((d) => d.actividades.map((a) => [a.id, a] as const)) ?? []);
  return <section className="seccion">
    <h2>Encuentros</h2>
    <p className="tenue">Cada actividad puede tener un encuentro. Se define desde su lugar en la agenda.</p>
    {(q.isPending || it.isPending) && <Cargando texto="Consultando encuentros" />}
    <Aviso error={q.error ?? it.error} />
    {(q.isError || it.isError) && <Boton variante="secundario" onClick={() => { q.refetch(); it.refetch(); }}>Reintentar</Boton>}
    {q.data?.length === 0 && <p className="tenue">Todavía no hay encuentros para las actividades del viaje.</p>}
    <ul className="lista">{q.data?.map((p) => <li key={p.id} className="fila fila-confirmado">
      <span className="fila-titulo"><a href={`/viajes/${viajeId}/itinerario#actividad-${p.actividadId}`}>{actividades.get(p.actividadId)?.titulo ?? 'Ver actividad'}</a><small>{p.nombre} · {new Date(p.fechaHora).toLocaleString('es-AR', { dateStyle: 'medium', timeStyle: 'short' })} · {p.ubicacion.nombre}</small></span>
    </li>)}</ul>
  </section>;
}

export function EncuentroActividad({ actividad }: { actividad: Actividad }) {
  const { viajeId, esOrg } = useViaje();
  const q = useQuery({ queryKey: ['puntos', viajeId], queryFn: () => get<PuntoEncuentro[]>(`/viajes/${viajeId}/puntos-encuentro`) });
  const p = q.data?.find((punto) => punto.actividadId === actividad.id);
  const [editando, setEditando] = useState(false);
  const quitar = useAccion((id: string) => del(`/viajes/${viajeId}/puntos-encuentro/${id}`), [['puntos', viajeId], ['mapa', viajeId]]);
  return <div className="actividad-encuentro">
    {q.isPending && <small role="status">Consultando encuentro…</small>}
    <Aviso error={q.error ?? quitar.error} />
    {q.isError && <Boton variante="fantasma" onClick={() => q.refetch()}>Reintentar encuentro</Boton>}
    {p && <div><strong>Encuentro: {p.nombre}</strong><p>{new Date(p.fechaHora).toLocaleString('es-AR', { dateStyle: 'medium', timeStyle: 'short' })} · {p.ubicacion.nombre}</p></div>}
    {esOrg && q.isSuccess && <div className="acciones">
      <Boton variante="fantasma" aria-label={`${p ? 'Editar' : 'Agregar'} encuentro de ${actividad.titulo}`} onClick={() => setEditando(true)}>{p ? 'Editar encuentro' : 'Agregar encuentro'}</Boton>
      {p && <Boton variante="fantasma" disabled={quitar.isPending} onClick={() => confirm(`¿Quitar el encuentro de «${actividad.titulo}»?`) && quitar.mutate(p.id)}>Quitar encuentro</Boton>}
    </div>}
    <Hoja abierta={editando} alCerrar={() => setEditando(false)} titulo={`${p ? 'Editar' : 'Agregar'} encuentro`}>
      {editando && <FormularioEncuentro key={p?.id ?? actividad.id} actividad={actividad} punto={p} alTerminar={() => setEditando(false)} />}
    </Hoja>
  </div>;
}

function FormularioEncuentro({ actividad, punto, alTerminar }: { actividad: Actividad; punto?: PuntoEncuentro; alTerminar: () => void }) {
  const { viajeId, esOrg } = useViaje();
  const [nombre, setNombre] = useState(punto?.nombre ?? '');
  const inicial = punto ? new Date(new Date(punto.fechaHora).getTime() - new Date(punto.fechaHora).getTimezoneOffset() * 60000).toISOString().slice(0, 16) : '';
  const [cuando, setCuando] = useState(inicial);
  const [ubicacion, setUbicacion] = useState<UbicacionDto | null>(punto?.ubicacion ?? null);
  const guardar = useAccion(() => {
    const datos = { nombre, fechaHora: new Date(cuando).toISOString(), ubicacion };
    return punto ? put(`/viajes/${viajeId}/puntos-encuentro/${punto.id}`, datos) : post(`/viajes/${viajeId}/puntos-encuentro`, { ...datos, actividadId: actividad.id });
  }, [['puntos', viajeId], ['mapa', viajeId]], alTerminar);
  return <form className="pila" onSubmit={(e) => { e.preventDefault(); guardar.mutate(undefined); }}>
    <p>Actividad: <strong>{actividad.titulo}</strong></p>
    <Campo etiqueta="Lugar de encuentro" required maxLength={200} placeholder="Ej.: Puerta del hotel" value={nombre} onChange={(e) => setNombre(e.target.value)} />
    <Campo etiqueta="Día y hora del encuentro" type="datetime-local" required value={cuando} onChange={(e) => setCuando(e.target.value)} />
    <small className="ayuda">El encuentro tiene su propio horario. Revisalo si reprogramás la actividad.</small>
    <SelectorUbicacion viajeId={viajeId} puedeEditar={esOrg} valor={ubicacion} alCambiar={setUbicacion} />
    <Aviso error={guardar.error} />
    <Boton type="submit" disabled={guardar.isPending || !ubicacion}>{guardar.isPending ? 'Guardando…' : 'Guardar encuentro'}</Boton>
  </form>;
}
