'use client';

import Link from 'next/link';
import { Compass } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { post } from '../../shared/api';
import { rangoFechas } from '../../shared/formato';
import { useSesion } from '../../shared/sesion';
import { Aviso, Boton, useAccion } from '../../shared/ui';
import '../auth/cuenta.css';

export interface VistaInvitacion {
  viaje: { id: string; nombre: string; fechaInicio: string | null; fechaFin: string | null };
  estado: string;
  vigente: boolean;
}

/** Actor Invitado: recibe el enlace y puede unirse. */
export function Invitacion({ token, datos, error }: { token: string; datos: VistaInvitacion | null; error: string | null }) {
  const { usuario } = useSesion();
  const router = useRouter();
  const navegar = (r: string) => router.push(r);
  const inv = { data: datos };
  const aceptar = useAccion(() => post<{ viajeId: string }>(`/invitaciones/${token}/aceptar`), [['viajes']], (r) => navegar(`/viajes/${r.viajeId}`));

  const volver = encodeURIComponent(`/invitacion/${token}`);
  return (
    <main className="invitacion invitacion-cuenta">
      <Link href="/" className="cuenta-marca"><Compass size={25} aria-hidden="true" /><span>Ruta en grupo</span></Link>
      <Aviso error={error} />
      {inv.data && (
        <article className="invitacion-tarjeta">
          <p>Te invitaron a</p>
          <h1 className="viaje-titulo">{inv.data.viaje.nombre}</h1>
          <p className="viaje-meta">{rangoFechas(inv.data.viaje.fechaInicio, inv.data.viaje.fechaFin)}</p>
          {!inv.data.vigente ? (
            <Aviso tipo="atencion" error="Esta invitación ya no está disponible. Puede haber vencido o haber sido revocada. Pedile una nueva al organizador." />
          ) : !usuario ? (
            <div className="pila">
              <p>
                Te compartieron un enlace al viaje. Ingresá o creá tu cuenta para unirte.
              </p>
              <Link className="boton boton-primario" href={`/ingresar?modo=registro&volver=${volver}`}>
                Crear cuenta
              </Link>
              <Link className="boton boton-secundario" href={`/ingresar?volver=${volver}`}>
                Ya tengo cuenta
              </Link>
            </div>
          ) : (
            <div className="pila">
              <Aviso error={aceptar.error} />
              <Boton onClick={() => aceptar.mutate(undefined)} disabled={aceptar.isPending}>
                {aceptar.isPending ? 'Uniéndote…' : 'Unirme al viaje'}
              </Boton>
            </div>
          )}
        </article>
      )}
      <Link href="/">Volver a mis viajes</Link>
    </main>
  );
}
