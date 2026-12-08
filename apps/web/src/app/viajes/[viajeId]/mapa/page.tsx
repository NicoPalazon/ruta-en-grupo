'use client';

import dynamic from 'next/dynamic';

/** MapLibre necesita `window`: el mapa se carga solo en el navegador. */
const Mapa = dynamic(() => import('../../../../features/mapa/Mapa').then((m) => m.Mapa), {
  ssr: false,
  loading: () => <p className="cargando">Cargando el mapa…</p>,
});

export default function Pagina() {
  return <Mapa />;
}
