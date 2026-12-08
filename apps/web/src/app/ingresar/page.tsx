import type { Metadata } from 'next';
import { Suspense } from 'react';
import { Acceso } from '../../features/auth/Acceso';

export const metadata: Metadata = { title: 'Ingresar' };

export default function Ingresar() {
  return (
    <Suspense>
      <Acceso />
    </Suspense>
  );
}
