import type { Metadata } from 'next';
import { Invitacion, VistaInvitacion } from '../../../features/viajes/Invitacion';
import { rangoFechas } from '../../../shared/formato';

/**
 * Server Component: la invitación se busca en el servidor (contra FastAPI, sin sesión) y llega ya renderizada.
 * generateMetadata arma la vista previa del enlace (Open Graph): cuando el organizador lo pega en el chat
 * del grupo, se ve el nombre y las fechas del viaje en lugar de un link pelado.
 */
const API_URL = process.env.API_URL ?? 'http://localhost:8000';

async function buscar(token: string): Promise<{ datos: VistaInvitacion | null; error: string | null }> {
  try {
    const r = await fetch(`${API_URL}/api/v1/invitaciones/${encodeURIComponent(token)}`, { cache: 'no-store' });
    if (r.status === 404) return { datos: null, error: 'Esta invitación no existe. Revisá el enlace o pedile uno nuevo al organizador.' };
    if (!r.ok) return { datos: null, error: 'No pudimos cargar la invitación. Probá de nuevo en un rato.' };
    return { datos: await r.json(), error: null };
  } catch {
    return { datos: null, error: 'No pudimos conectarnos con el servidor. Probá de nuevo en un rato.' };
  }
}

type Props = { params: Promise<{ token: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { datos } = await buscar((await params).token);
  if (!datos) return { title: 'Invitación' };
  const titulo = `Te invitaron a ${datos.viaje.nombre}`;
  const descripcion = `${rangoFechas(datos.viaje.fechaInicio, datos.viaje.fechaFin)}. Sumate para votar planes y dividir gastos con el grupo.`;
  return { title: titulo, description: descripcion, openGraph: { title: titulo, description: descripcion, type: 'website' }, robots: { index: false } };
}

export default async function PaginaInvitacion({ params }: Props) {
  const { token } = await params;
  const { datos, error } = await buscar(token);
  return <Invitacion token={token} datos={datos} error={error} />;
}
