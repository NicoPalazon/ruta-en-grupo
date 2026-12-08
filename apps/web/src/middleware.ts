import { NextResponse, type NextRequest } from 'next/server';

/** Redirige si falta la cookie. FastAPI valida la sesión y los permisos. */
export function middleware(request: NextRequest) {
  if (request.cookies.has('__Host-sesion') || request.cookies.has('sesion')) return NextResponse.next();

  const { pathname, search } = request.nextUrl;
  const destino = new URL('/ingresar', request.url);
  destino.searchParams.set('volver', pathname + search);
  return NextResponse.redirect(destino);
}

export const config = {
  // Solo las rutas que hoy envuelve `RequiereSesion`. Quedan públicas /ingresar y /invitacion/[token]
  // (vista previa del enlace para quien todavía no tiene cuenta).
  matcher: ['/', '/perfil', '/invitaciones', '/viajes/:path*'],
};
