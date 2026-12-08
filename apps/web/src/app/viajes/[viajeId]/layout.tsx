import type { ReactNode } from 'react';
import { ViajeLayout } from '../../../features/viajes/ViajeLayout';
import { RequiereSesion } from '../../../shared/sesion';

/**
 * Layout anidado del viaje: NO se desmonta al cambiar de sección (Hoy, Decidir, Mapa…), así la
 * conexión WebSocket y el GPS de "compartir mi ubicación" siguen vivos mientras navegás.
 */
export default async function Layout({ children, params }: { children: ReactNode; params: Promise<{ viajeId: string }> }) {
  const { viajeId } = await params;
  return (
    <RequiereSesion>
      <ViajeLayout viajeId={viajeId}>{children}</ViajeLayout>
    </RequiereSesion>
  );
}
