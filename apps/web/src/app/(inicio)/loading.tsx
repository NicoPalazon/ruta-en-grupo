import { CuentaLayout } from '../../features/auth/CuentaLayout';
import { Cargando } from '../../shared/ui';

/**
 * Se muestra apenas se pide la página, mientras el Server Component espera a FastAPI.
 * Next lo envuelve en un <Suspense> y reemplaza este contenido cuando llegan los datos (streaming).
 */
export default function CargandoInicio() {
  return (
    <CuentaLayout>
      <Cargando texto="Cargando tus viajes" />
    </CuentaLayout>
  );
}
