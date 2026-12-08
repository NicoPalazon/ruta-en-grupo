'use client';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ReactNode, useState } from 'react';
import { SesionProvider } from '../shared/sesion';
import { UbicacionProvider } from '../shared/ubicacion-gps';

export function Providers({ children }: { children: ReactNode }) {
  const [qc] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, retry: 1, refetchOnWindowFocus: true } } }));
  return (
    <QueryClientProvider client={qc}>
      <SesionProvider><UbicacionProvider>{children}</UbicacionProvider></SesionProvider>
    </QueryClientProvider>
  );
}
