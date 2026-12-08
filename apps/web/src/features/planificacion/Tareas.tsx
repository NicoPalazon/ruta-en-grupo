'use client';

import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { get, post, put } from '../../shared/api';
import { fechaLarga } from '../../shared/formato';
import type { Tarea } from '../../shared/tipos';
import { Aviso, Boton, Campo, Cargando, Estado, Hoja, Selector, useAccion } from '../../shared/ui';
import { useViaje } from '../viajes/ViajeLayout';
import './organizacion.css';

const ESTADO_TAREA = {
  PENDIENTE: 'Pendiente',
  EN_CURSO: 'En curso',
  COMPLETADA: 'Hecha',
} as const;

export function Tareas() {
  const { viajeId, esOrg, yoId, nombre, miembros } = useViaje();
  const q = useQuery({
    queryKey: ['tareas', viajeId],
    queryFn: () => get<Tarea[]>(`/viajes/${viajeId}/tareas`),
  });
  const [creando, setCreando] = useState(false);
  const k = [['tareas', viajeId]];
  const cambiar = useAccion((p: { id: string; accion: string }) => post(`/viajes/${viajeId}/tareas/${p.id}/${p.accion}`), k);
  const asignar = useAccion(
    (p: { id: string; responsableId: string | null }) =>
      put(`/viajes/${viajeId}/tareas/${p.id}/responsable`, {
        responsableId: p.responsableId,
      }),
    k,
  );
  const tareas = [...(q.data ?? [])].sort((a, b) => Number(a.estado === 'COMPLETADA') - Number(b.estado === 'COMPLETADA'));
  return (
    <section className="seccion">
      <div className="titulo-con-accion">
        <h2 className="solo-lector">Tareas</h2>
        {esOrg && (
          <Boton variante="secundario" onClick={() => setCreando(true)}>
            Nueva tarea
          </Boton>
        )}
      </div>
      <p className="tenue">Quién se encarga de cada pendiente del viaje.</p>
      {q.isPending && <Cargando texto="Consultando tareas" />}
      <Aviso error={q.error} />
      {q.isError && (
        <Boton variante="secundario" onClick={() => q.refetch()}>
          Reintentar tareas
        </Boton>
      )}
      {q.data?.length === 0 && (
        <p className="tenue">No hay tareas. {esOrg ? 'Repartí quién se encarga de qué: reservar, comprar, llevar.' : ''}</p>
      )}
      <ul className="lista">
        {tareas.map((t) => {
          const puedo = esOrg || !t.responsableId || t.responsableId === yoId;
          return (
            <li key={t.id} className={`fila ${t.estado === 'COMPLETADA' ? 'fila-cerrado' : t.vencida ? 'fila-alerta' : 'fila-neutro'}`}>
              <input
                type="checkbox"
                aria-label={`Marcar "${t.titulo}" como hecha`}
                checked={t.estado === 'COMPLETADA'}
                disabled={!puedo}
                onChange={() =>
                  cambiar.mutate({
                    id: t.id,
                    accion: t.estado === 'COMPLETADA' ? 'reabrir' : 'completar',
                  })
                }
              />
              <span className="fila-titulo">
                <span className={t.estado === 'COMPLETADA' ? 'tachado' : ''}>{t.titulo}</span>
                <small>
                  {t.responsableId ? nombre(t.responsableId) : 'Sin responsable'}
                  {t.fechaLimite && `, ${t.vencida ? 'venció' : 'hasta'} el ${fechaLarga(t.fechaLimite)}`}
                </small>
              </span>
              {esOrg ? (
                <select
                  aria-label="Responsable"
                  value={t.responsableId ?? ''}
                  onChange={(e) =>
                    asignar.mutate({
                      id: t.id,
                      responsableId: e.target.value || null,
                    })
                  }
                >
                  <option value="">Sin responsable</option>
                  {miembros.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.nombre}
                    </option>
                  ))}
                </select>
              ) : (
                <Estado tono={t.estado === 'COMPLETADA' ? 'confirmado' : 'neutro'}>{ESTADO_TAREA[t.estado]}</Estado>
              )}
            </li>
          );
        })}
      </ul>
      <Aviso error={cambiar.error ?? asignar.error} />
      <Hoja abierta={creando} alCerrar={() => setCreando(false)} titulo="Nueva tarea">
        <NuevaTarea alTerminar={() => setCreando(false)} />
      </Hoja>
    </section>
  );
}

function NuevaTarea({ alTerminar }: { alTerminar: () => void }) {
  const { viajeId, miembros } = useViaje();
  const [f, setF] = useState({
    titulo: '',
    fechaLimite: '',
    responsableId: '',
  });
  const crear = useAccion(
    () =>
      post(`/viajes/${viajeId}/tareas`, {
        titulo: f.titulo,
        fechaLimite: f.fechaLimite || null,
        responsableId: f.responsableId || null,
      }),
    [['tareas', viajeId]],
    alTerminar,
  );
  return (
    <form
      className="pila"
      onSubmit={(e) => {
        e.preventDefault();
        crear.mutate(undefined);
      }}
    >
      <Campo
        etiqueta="Qué hay que hacer"
        required
        placeholder="Ej.: Reservar el auto"
        value={f.titulo}
        onChange={(e) => setF({ ...f, titulo: e.target.value })}
      />
      <div className="dos-columnas">
        <Selector etiqueta="Responsable" value={f.responsableId} onChange={(e) => setF({ ...f, responsableId: e.target.value })}>
          <option value="">Sin asignar</option>
          {miembros.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nombre}
            </option>
          ))}
        </Selector>
        <Campo etiqueta="Fecha límite" type="date" value={f.fechaLimite} onChange={(e) => setF({ ...f, fechaLimite: e.target.value })} />
      </div>
      <Aviso error={crear.error} />
      <Boton type="submit" disabled={crear.isPending}>
        Crear tarea
      </Boton>
    </form>
  );
}
