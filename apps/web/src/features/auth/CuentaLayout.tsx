'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import type { ReactNode } from 'react';
import { useSesion } from '../../shared/sesion';
import { mensajeDeError } from '../../shared/api';
import { iniciales } from '../../shared/formato';
import { BotonModo, Marca, MenuCuenta } from '../../shared/marca';
import './cuenta.css';

/** Pantallas fuera de un viaje: barra simple con la marca, pestañas en mono y la cuenta. */
export function CuentaLayout({ children }: { children: ReactNode }) {
  const ruta = usePathname();
  const { usuario, salir } = useSesion();
  return (
    <div className="cuenta-app">
      <a href="#contenido-cuenta" className="cuenta-saltar">Saltar al contenido</a>
      <header className="cuenta-barra">
        <Marca tam={26} />
        <nav aria-label="Navegación de cuenta">
          <Link href="/" aria-current={ruta === '/' ? 'page' : undefined}>Viajes</Link>
          <Link href="/perfil" aria-current={ruta === '/perfil' ? 'page' : undefined}>Perfil</Link>
        </nav>
        <div className="barra-v2-derecha">
          <BotonModo />
          <MenuCuenta iniciales={iniciales(usuario?.nombre ?? 'Usuario')} nombre={usuario?.nombre ?? 'Tu cuenta'}>
            <Link href="/perfil">Perfil</Link>
            <button type="button" onClick={() => salir().catch((e) => window.alert(`No se pudo cerrar la sesión. ${mensajeDeError(e)}`))}>
              Cerrar sesión
            </button>
          </MenuCuenta>
        </div>
      </header>
      <main className="cuenta-contenido" id="contenido-cuenta">
        {children}
      </main>
    </div>
  );
}
