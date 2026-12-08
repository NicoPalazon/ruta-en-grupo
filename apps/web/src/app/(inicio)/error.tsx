'use client';

import { useRouter } from 'next/navigation';
import { useTransition } from 'react';
import { CuentaLayout } from '../../features/auth/CuentaLayout';
import { Boton } from '../../shared/ui';

/**
 * Límite de error del segmento: si el Server Component lanza (API caída, 5xx), Next muestra esto en
 * lugar de la página, sin romper el resto de la app (el encabezado sigue).
 *
 * Tiene que ser Client Component porque reintenta desde el navegador. `reset()` solo vuelve a
 * dibujar en el cliente; para que el Server Component vuelva a pedir los datos a FastAPI hace falta
 * `router.refresh()`. Las dos juntas, dentro de una transición, reintentan de verdad.
 */
export default function ErrorInicio({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const router = useRouter();
  const [reintentando, iniciar] = useTransition();
  const reintentar = () =>
    iniciar(() => {
      router.refresh();
      reset();
    });
  return (
    <CuentaLayout>
      <section className="cuenta-vacio" role="alert">
        <h1>No pudimos cargar tus viajes</h1>
        <p>El servidor no respondió. Probá de nuevo en un momento.</p>
        <Boton onClick={reintentar} disabled={reintentando}>
          {reintentando ? 'Reintentando…' : 'Reintentar'}
        </Boton>
      </section>
    </CuentaLayout>
  );
}
