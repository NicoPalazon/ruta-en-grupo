'use client';

import dynamic from 'next/dynamic';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { get, put } from './api';
import { Aviso, Boton, Selector, useAccion } from './ui';
import type { UbicacionDto } from './tipos';

/** MapLibre usa `window`: el selector se carga solo en el navegador (sin SSR). */
const MapaSelector = dynamic(() => import('./mapa-base').then((m) => m.SelectorUbicacion), {
  ssr: false,
  loading: () => <div className="selector-ubicacion-mapa" aria-busy="true" />,
});

export function SelectorUbicacion({ viajeId, valor, alCambiar, puedeEditar = false }: {
  viajeId: string; valor: UbicacionDto | null; alCambiar: (u: UbicacionDto | null) => void; puedeEditar?: boolean;
}) {
  const lugares = useQuery({ queryKey: ['ubicaciones', viajeId], queryFn: () => get<UbicacionDto[]>(`/viajes/${viajeId}/ubicaciones`) });
  const [edicion, setEdicion] = useState<UbicacionDto | null>(null);
  const seleccionado = lugares.data?.find((l) => l.id === valor?.id) ?? valor;
  const guardar = useAccion((datos: UbicacionDto) => put<UbicacionDto>(`/viajes/${viajeId}/ubicaciones/${datos.id}`, datos),
    [['ubicaciones', viajeId], ['propuestas', viajeId], ['decisiones', viajeId], ['itinerario', viajeId], ['puntos', viajeId], ['mapa', viajeId]],
    (lugar) => { alCambiar(lugar); setEdicion(null); });
  return <div className="pila">
    <Selector etiqueta="Ubicación" value={valor?.id ?? ''} disabled={guardar.isPending} onChange={(e) => {
      setEdicion(null); alCambiar(lugares.data?.find((l) => l.id === e.target.value) ?? null);
    }}>
      <option value="">Marcar un lugar nuevo</option>
      {lugares.data?.map((l) => <option key={l.id} value={l.id}>{l.nombre}{l.direccion ? ` · ${l.direccion}` : ''}</option>)}
    </Selector>
    <Aviso error={lugares.error ?? guardar.error} />
    {seleccionado?.id ? <>
      <p className="tenue">{seleccionado.nombre} · {seleccionado.latitud.toFixed(4)}, {seleccionado.longitud.toFixed(4)}</p>
      {puedeEditar && !edicion && <Boton type="button" variante="fantasma" onClick={() => setEdicion(seleccionado)}>Corregir lugar compartido</Boton>}
      {edicion && <section className="pila" aria-label="Corregir ubicación compartida">
        <p>La corrección se aplicará a todas las propuestas, actividades y encuentros que usan este lugar.</p>
        <MapaSelector key={`editar-${edicion.id}`} valor={edicion} alCambiar={(u) => { if (u) setEdicion({ ...u, id: edicion.id }); }} />
        <div className="acciones"><Boton type="button" disabled={guardar.isPending} onClick={() => guardar.mutate(edicion)}>Guardar corrección</Boton>
          <Boton type="button" variante="fantasma" disabled={guardar.isPending} onClick={() => setEdicion(null)}>Cancelar</Boton></div>
      </section>}
    </> : <MapaSelector key="nuevo" valor={valor} alCambiar={alCambiar} />}
  </div>;
}
