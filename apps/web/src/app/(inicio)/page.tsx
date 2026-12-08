import { MisViajes } from '../../features/viajes/MisViajes';
import { apiDelServidor } from '../../shared/api-servidor';

/**
 * Server Component (WEB-02): los viajes se piden a FastAPI desde el servidor de
 * Next y el HTML llega con los datos. Mientras espera, Next muestra `loading.tsx` (streaming);
 * si la API falla, `error.tsx`. `MisViajes` sigue siendo Client Component porque es interactivo
 * (crear un viaje): recibe estos datos como punto de partida y React Query los mantiene al día.
 *
 * No hace falta `RequiereSesion`: `apiDelServidor` ya comprobó la sesión contra la API.
 */
export default async function Inicio() {
  const { api, datos } = await apiDelServidor('/');
  const viajes = await datos(api.GET('/api/v1/viajes'));
  return <MisViajes viajesIniciales={viajes} />;
}
