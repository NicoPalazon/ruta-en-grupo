'use client';

import { useQuery } from '@tanstack/react-query';
import { useEffect, useId, useState } from 'react';
import { apiTipada, datos } from '../../shared/api';
import type { Esquemas } from '../../shared/api';
import { Aviso, Campo } from '../../shared/ui';
import './buscar-lugar-mapa.css';

export type LugarMapa = Esquemas['LugarMapaSalida'];

const paises = new Intl.DisplayNames('es', { type: 'region' });

export function etiquetaLugar(lugar: LugarMapa) {
  return `${lugar.nombre}, ${paises.of(lugar.pais) ?? lugar.pais}`;
}

export function BuscadorLugarMapa({ texto, elegido, alEscribir, alElegir }: {
  texto: string;
  elegido: LugarMapa | null;
  alEscribir: (texto: string) => void;
  alElegir: (lugar: LugarMapa) => void;
}) {
  const listaId = useId();
  const [abierta, setAbierta] = useState(false);
  const [indice, setIndice] = useState(-1);
  const [consulta, setConsulta] = useState('');
  const termino = texto.trim();

  useEffect(() => {
    if (elegido || termino.length < 2) return;
    const espera = setTimeout(() => setConsulta(termino), 250);
    return () => clearTimeout(espera);
  }, [elegido, termino]);

  const buscar = abierta && !elegido && termino.length >= 2;
  const alDia = buscar && consulta === termino;
  const lugares = useQuery({
    queryKey: ['lugares-mapa', consulta],
    queryFn: ({ signal }) => datos(apiTipada.GET('/api/v1/lugares-mapa', { params: { query: { q: consulta } }, signal })),
    enabled: alDia,
  });
  const opciones = alDia ? lugares.data ?? [] : [];
  const elegir = (lugar: LugarMapa) => {
    alElegir(lugar);
    setAbierta(false);
    setIndice(-1);
  };

  return (
    <div className="buscador-lugar-mapa" onBlur={(e) => {
      if (!e.currentTarget.contains(e.relatedTarget)) setAbierta(false);
    }}>
      <Campo etiqueta="Lugar inicial del mapa" placeholder="Ej.: Bariloche" autoComplete="off" maxLength={80}
        value={texto}
        role="combobox"
        aria-autocomplete="list"
        aria-controls={listaId}
        aria-expanded={opciones.length > 0}
        aria-activedescendant={opciones[indice] ? `${listaId}-${opciones[indice].id}` : undefined}
        onFocus={() => setAbierta(true)}
        onChange={(e) => {
          alEscribir(e.target.value);
          setAbierta(true);
          setIndice(-1);
        }}
        onKeyDown={(e) => {
          if (e.key === 'Escape' && abierta) {
            e.preventDefault();
            setAbierta(false);
            setIndice(-1);
          } else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && opciones.length) {
            e.preventDefault();
            const paso = e.key === 'ArrowDown' ? 1 : -1;
            setIndice(indice < 0 && paso < 0 ? opciones.length - 1 : (indice + paso + opciones.length) % opciones.length);
          } else if (e.key === 'Enter' && opciones[indice]) {
            e.preventDefault();
            elegir(opciones[indice]);
          }
        }}
      />
      <ul id={listaId} role="listbox" aria-label="Lugares sugeridos"
        className="sugerencias-lugar-mapa" hidden={!opciones.length}>
        {opciones.map((lugar, i) => (
          <li key={lugar.id} id={`${listaId}-${lugar.id}`} role="option" aria-selected={indice === i}
            onMouseDown={(e) => e.preventDefault()} onClick={() => elegir(lugar)}>
            <span>{etiquetaLugar(lugar)}</span>
            {lugar.region && <small>{lugar.region}</small>}
          </li>
        ))}
      </ul>
      {buscar && (!alDia || lugares.isFetching) && <small role="status">Buscando lugares…</small>}
      {alDia && lugares.isSuccess && opciones.length === 0 && <small role="status">No encontramos lugares con ese nombre.</small>}
      {alDia && <Aviso error={lugares.error} />}
      {termino && !elegido && <small>Elegí una sugerencia o dejá el campo vacío.</small>}
      <small><a href="https://www.geonames.org/" target="_blank" rel="noreferrer">Datos de GeoNames</a></small>
    </div>
  );
}
