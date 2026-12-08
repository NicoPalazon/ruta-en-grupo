import { Perfil } from '../../features/auth/Perfil';
import { RequiereSesion } from '../../shared/sesion';

export const metadata = { title: 'Perfil' };
export default function PaginaPerfil() {
  return <RequiereSesion><Perfil /></RequiereSesion>;
}
