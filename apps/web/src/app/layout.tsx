import type { Metadata, Viewport } from 'next';
import type { ReactNode } from 'react';
import './globals.css';
import '../shared/marca.css';
import { Providers } from './providers';

export const metadata: Metadata = {
  title: { default: 'Ruta en grupo', template: '%s · Ruta en grupo' },
  description: 'El itinerario, las votaciones y quién le debe a quién, en un solo lugar.',
  icons: { icon: '/icono.svg' },
};

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#faf9fc' },
    { media: '(prefers-color-scheme: dark)', color: '#0d0a12' },
  ],
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

// Se ejecuta antes del primer pintado: aplica el modo guardado (o el del sistema) sin parpadeo.
const MODO_INICIAL = `try{var m=localStorage.getItem('ruta.modo');if(m!=='claro'&&m!=='oscuro'){m=matchMedia('(prefers-color-scheme: dark)').matches?'oscuro':'claro'}document.documentElement.dataset.modo=m}catch(e){}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es-AR" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: MODO_INICIAL }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
