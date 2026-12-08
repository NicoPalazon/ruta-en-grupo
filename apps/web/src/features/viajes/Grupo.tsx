'use client';

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import '../planificacion/organizacion.css';
import { del, get, post } from '../../shared/api';
import { fechaCorta } from '../../shared/formato';
import { Aviso, Avatar, Boton, Campo, useAccion } from '../../shared/ui';
import { useViaje } from './ViajeLayout';

export function Grupo() {
  return (
    <div className="organizacion grupo">
      <h2 className="solo-lector">Grupo</h2>
      <Integrantes />
    </div>
  );
}

function Integrantes() {
  const { viaje, viajeId, esOrg, yoId } = useViaje();
  const k = [['viaje', viajeId]];
  const promover = useAccion((id: string) => post(`/viajes/${viajeId}/miembros/${id}/transferir-organizacion`), k);

  const retirar = useAccion((id: string) => del(`/viajes/${viajeId}/miembros/${id}`), k);

  return (
    <section className="seccion">
      <h3>Integrantes</h3>
      <ul className="lista">
        {viaje.miembros.map((m) => (
          <li key={m.id} className="fila fila-neutro">
            <Avatar nombre={m.nombre} />
            <span className="fila-titulo">
              <span>{m.id === yoId ? `${m.nombre} (vos)` : m.nombre}</span>
              <small>{m.rol === 'ORGANIZADOR' ? 'Organiza' : 'Integrante'}{m.compartiendoUbicacion ? ', comparte su ubicación' : ''}</small>
            </span>
            {esOrg && m.rol !== 'ORGANIZADOR' && (
              <div className="acciones">
                <Boton variante="fantasma" disabled={promover.isPending || retirar.isPending}
                  onClick={() => confirm(`¿Transferir la organización a ${m.nombre}? Vos pasarás a ser integrante.`) && promover.mutate(m.id)}>
                  Transferir organización
                </Boton>
                <Boton variante="fantasma" disabled={promover.isPending || retirar.isPending}
                  onClick={() => confirm(`¿Retirar a ${m.nombre} del viaje? Va a perder acceso y su última ubicación se borrará.`) && retirar.mutate(m.id)}>
                  Retirar
                </Boton>
              </div>
            )}
          </li>
        ))}
      </ul>
      <Aviso error={promover.error ?? retirar.error} />
      {esOrg && (
        <section className="grupo-invitaciones" aria-labelledby="invitar-al-grupo">
          <h3 id="invitar-al-grupo">Invitaciones</h3>
          <EnlaceGeneral />
        </section>
      )}
    </section>
  );
}

interface EnlaceViaje { token: string; fechaVencimiento: string; vigente: boolean; revocado: boolean }

function EnlaceGeneral() {
  const { viajeId, viaje } = useViaje();
  const ruta = `/viajes/${viajeId}/enlace-invitacion`;
  const claves = [['enlace-invitacion', viajeId]];
  const q = useQuery({ queryKey: claves[0], queryFn: () => get<EnlaceViaje | null>(ruta) });
  const crear = useAccion(() => post<EnlaceViaje>(ruta), claves);
  const revocar = useAccion(() => del(ruta), claves);
  const url = q.data ? `${location.origin}/invitacion/${q.data.token}` : '';
  return <section className="grupo-enlace">
    <h4>Enlace del viaje</h4>
    <p className="tenue">Cualquiera que tenga el enlace puede unirse con su cuenta. Vence a los 7 días y podés revocarlo.</p>
    <Aviso error={q.error ?? crear.error ?? revocar.error} />
    {q.isPending ? <p role="status">Consultando enlace…</p> : q.isError ? <Boton variante="secundario" onClick={() => q.refetch()}>Reintentar</Boton> : <>
      {q.data?.vigente && <><Campo etiqueta="Enlace para compartir" readOnly value={url} /><small className="tenue">Vence el {fechaCorta(q.data.fechaVencimiento.slice(0, 10))}.</small></>}
      {q.data && !q.data.vigente && <p className="tenue">El enlace anterior {viaje.estado !== 'ACTIVO' ? 'no admite altas porque el viaje finalizó' : q.data.revocado ? 'fue revocado' : 'venció'}.</p>}
      <div className="acciones">
        {q.data?.vigente && <><CopiarEnlace key={url} enlace={url} /><Boton variante="fantasma" disabled={revocar.isPending || crear.isPending} onClick={() => confirm('¿Revocar el enlace? Quienes ya se unieron seguirán en el viaje.') && revocar.mutate(undefined)}>Revocar</Boton></>}
        <Boton variante="secundario" disabled={viaje.estado !== 'ACTIVO' || crear.isPending || revocar.isPending} onClick={() => {
          if (!q.data?.vigente || confirm('¿Generar otro enlace? El anterior dejará de funcionar.')) crear.mutate(undefined);
        }}>{crear.isPending ? 'Generando…' : q.data?.vigente ? 'Reemplazar enlace' : 'Generar enlace'}</Boton>
      </div>
    </>}
  </section>;
}

function CopiarEnlace({ enlace }: { enlace: string }) {
  const [estado, setEstado] = useState('');
  return <span className="grupo-copiar"><Boton variante="secundario" onClick={async () => {
    try {
      if (!navigator.clipboard) throw new Error('Portapapeles no disponible');
      await navigator.clipboard.writeText(enlace); setEstado('Enlace copiado');
    } catch { setEstado('No se pudo copiar. Seleccioná el enlace y copialo manualmente.'); }
  }}>Copiar enlace</Boton><small role="status">{estado}</small></span>;
}
