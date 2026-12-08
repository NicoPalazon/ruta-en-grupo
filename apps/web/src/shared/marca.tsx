'use client';

/**
 * Piezas de identidad del rediseño v2 (ver lienzo de diseño y docs/decisiones/0020).
 * Inspiración: Cult UI (Dynamic Island, Dock, Vote Tally), manu.im (palabra con punto), Rauno/Skiper (detalle).
 * Movimiento con Motion: resortes cortos donde algo cambia de verdad; se apaga con prefers-reduced-motion.
 */
import Link from 'next/link';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import type { LucideIcon } from 'lucide-react';
import { ReactNode, useEffect, useId, useRef, useState } from 'react';

const RESORTE = { type: 'spring', stiffness: 380, damping: 26 } as const;

/* ---------- Modo claro / oscuro ---------- */

type Modo = 'claro' | 'oscuro';

export function useModo(): [Modo, () => void] {
  const [modo, setModo] = useState<Modo>('claro');
  useEffect(() => {
    setModo(document.documentElement.dataset.modo === 'oscuro' ? 'oscuro' : 'claro');
  }, []);
  const alternar = () => {
    const nuevo: Modo = modo === 'claro' ? 'oscuro' : 'claro';
    document.documentElement.dataset.modo = nuevo;
    try {
      localStorage.setItem('ruta.modo', nuevo);
    } catch {
      /* sin almacenamiento: dura lo que la pestaña */
    }
    setModo(nuevo);
  };
  return [modo, alternar];
}

export function BotonModo() {
  const [modo, alternar] = useModo();
  return (
    <button type="button" className="boton boton-fantasma" onClick={alternar} aria-label={modo === 'claro' ? 'Pasar a modo oscuro' : 'Pasar a modo claro'}>
      <span className="boton-modo-largo">Modo </span>
      {modo === 'claro' ? 'oscuro' : 'claro'}
    </button>
  );
}

/* ---------- Marca y títulos ---------- */

export function Marca({ tam = 22 }: { tam?: number }) {
  return (
    <Link href="/" className="marca-ruta" style={{ fontSize: tam }} aria-label="Ruta en grupo: tus viajes">
      ruta<span className="punto">.</span>
    </Link>
  );
}

/** La palabra gigante con punto de color: «gastos.» con una etiqueta en mono arriba. */
export function TituloSeccion({ etiqueta, palabra, bajada, children }: { etiqueta: string; palabra: string; bajada?: string; children?: ReactNode }) {
  return (
    <header className="titulo-v2">
      <div className="titulo-v2-texto">
        <span className="etiqueta-v2"><span className="cuadradito" aria-hidden="true" />{etiqueta}</span>
        <h1 className="palabra-v2">
          {palabra}
          <span className="punto">.</span>
        </h1>
      </div>
      {bajada && <p className="titulo-v2-bajada">{bajada}</p>}
      {children && <div className="titulo-v2-acciones">{children}</div>}
    </header>
  );
}

/* ---------- Votos: palitos de conteo ---------- */

export function Palitos({ cantidad, etiqueta }: { cantidad: number; etiqueta?: string }) {
  const reducido = useReducedMotion();
  return (
    <span className="palitos" aria-label={etiqueta ?? `${cantidad} ${cantidad === 1 ? 'voto' : 'votos'}`} role="img">
      {Array.from({ length: cantidad }, (_, i) => (
        <motion.span
          key={i}
          className="palito"
          initial={reducido ? false : { scaleY: 0 }}
          animate={{ scaleY: 1 }}
          transition={{ ...RESORTE, stiffness: 500, delay: i * 0.05 }}
        />
      ))}
    </span>
  );
}

/* ---------- Isla dinámica ---------- */

/**
 * Arriba al centro: lo que pasa ahora en el viaje. Al tocarla se expande (morph con layout de Motion)
 * y muestra `children`. Reemplaza al encabezado y a la barra lateral.
 */
export function Isla({ resumen, children, etiqueta }: { resumen: ReactNode; children: ReactNode; etiqueta: string }) {
  const [abierta, setAbierta] = useState(false);
  const id = useId();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!abierta) return;
    const cerrar = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setAbierta(false);
    };
    document.addEventListener('mousedown', cerrar);
    document.addEventListener('keydown', cerrar);
    return () => {
      document.removeEventListener('mousedown', cerrar);
      document.removeEventListener('keydown', cerrar);
    };
  }, [abierta]);
  return (
    <motion.div ref={ref} layout className="isla" data-abierta={abierta} transition={RESORTE}>
      <motion.button layout="position" type="button" className="isla-resumen" aria-expanded={abierta} aria-controls={id} aria-label={etiqueta} onClick={() => setAbierta((a) => !a)}>
        {resumen}
      </motion.button>
      <AnimatePresence initial={false}>
        {abierta && (
          <motion.div
            id={id}
            className="isla-cuerpo"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            onClick={(e) => {
              if ((e.target as HTMLElement).closest('a')) setAbierta(false);
            }}
          >
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

/* ---------- Dock ---------- */

export interface ItemDock {
  href: string;
  texto: string;
  icono: LucideIcon;
  activo: boolean;
  aviso?: number;
}

/** Abajo al centro: las secciones del viaje. El activo crece y lleva un punto Bengala. */
export function Dock({ items, etiqueta }: { items: ItemDock[]; etiqueta: string }) {
  return (
    <nav className="dock" aria-label={etiqueta}>
      {items.map(({ href, texto, icono: Icono, activo, aviso }) => (
        <Link key={href} href={href} className="dock-item" aria-current={activo ? 'page' : undefined}>
          <motion.span className="dock-icono" layout transition={RESORTE} whileHover={{ y: -4, scale: 1.08 }}>
            <Icono aria-hidden="true" size={19} strokeWidth={1.8} />
            {!!aviso && <span className="dock-aviso">{aviso}</span>}
          </motion.span>
          <span className="dock-texto">{texto}</span>
          <span className="dock-punto" aria-hidden="true" />
        </Link>
      ))}
    </nav>
  );
}

/* ---------- Menú de cuenta ---------- */

/** Menú simple con <details>: accesible con teclado y sin depender de una librería de menús. */
export function MenuCuenta({ iniciales, nombre, children }: { iniciales: string; nombre: string; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const cerrar = (e: MouseEvent) => {
      if (ref.current?.open && !ref.current.contains(e.target as Node)) ref.current.open = false;
    };
    document.addEventListener('mousedown', cerrar);
    return () => document.removeEventListener('mousedown', cerrar);
  }, []);
  return (
    <details ref={ref} className="menu-cuenta">
      <summary aria-label={`Menú de cuenta de ${nombre}`}>
        <span className="avatar" style={{ width: 34, height: 34, fontSize: 12 }}>{iniciales}</span>
      </summary>
      <div className="menu-cuenta-cuerpo" onClick={() => ref.current && (ref.current.open = false)}>
        <span className="menu-cuenta-nombre">{nombre}</span>
        {children}
      </div>
    </details>
  );
}
