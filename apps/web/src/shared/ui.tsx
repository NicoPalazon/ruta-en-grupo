'use client';

import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes, useEffect, useId, useRef } from 'react';
import { mensajeDeError } from './api';
import { iniciales } from './formato';

export function Boton({ variante = 'primario', className = '', ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variante?: 'primario' | 'secundario' | 'fantasma' | 'peligro' }) {
  return <button {...p} className={`boton boton-${variante} ${className}`} />;
}

export function Campo({ etiqueta, ayuda, ...p }: InputHTMLAttributes<HTMLInputElement> & { etiqueta: string; ayuda?: string }) {
  const id = useId();
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <input id={id} {...p} />
      {ayuda && <small>{ayuda}</small>}
    </div>
  );
}

export function CampoTexto({ etiqueta, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement> & { etiqueta: string }) {
  const id = useId();
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <textarea id={id} rows={3} {...p} />
    </div>
  );
}

export function Selector({ etiqueta, children, ...p }: SelectHTMLAttributes<HTMLSelectElement> & { etiqueta: string; children: ReactNode }) {
  const id = useId();
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <select id={id} {...p}>
        {children}
      </select>
    </div>
  );
}

export function Aviso({ error, tipo = 'error' }: { error: unknown; tipo?: 'error' | 'atencion' }) {
  if (!error) return null;
  const texto = typeof error === 'string' ? error : mensajeDeError(error);
  return (
    <p className={`aviso aviso-${tipo}`} role={tipo === 'error' ? 'alert' : 'status'}>
      {texto}
    </p>
  );
}

export function Vacio({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <div className="vacio">
      <p className="vacio-titulo">{titulo}</p>
      {children && <div className="vacio-cuerpo">{children}</div>}
    </div>
  );
}

export function Cargando({ texto = 'Cargando' }: { texto?: string }) {
  return (
    <p className="cargando" aria-live="polite">
      {texto}…
    </p>
  );
}

export function Avatar({ nombre, vivo = false, tam = 32 }: { nombre: string; vivo?: boolean; tam?: number }) {
  return (
    <span className={`avatar ${vivo ? 'avatar-vivo' : ''}`} style={{ width: tam, height: tam, fontSize: tam * 0.4 }} title={nombre} aria-label={nombre}>
      {iniciales(nombre)}
    </span>
  );
}

export function Estado({ tono, children }: { tono: 'propuesto' | 'confirmado' | 'neutro' | 'alerta' | 'cerrado'; children: ReactNode }) {
  return <span className={`estado estado-${tono}`}>{children}</span>;
}

/** Hoja modal accesible (usa <dialog>). En mobile sube desde abajo. */
export function Hoja({ abierta, alCerrar, titulo, children }: { abierta: boolean; alCerrar: () => void; titulo: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (abierta && !d.open) d.showModal();
    if (!abierta && d.open) d.close();
  }, [abierta]);
  return (
    <dialog ref={ref} className="hoja" onClose={alCerrar} onClick={(e) => e.target === ref.current && alCerrar()}>
      <div className="hoja-cuerpo">
        <header className="hoja-cabecera">
          <h2>{titulo}</h2>
          <button className="boton boton-fantasma hoja-cerrar" onClick={alCerrar} aria-label="Cerrar">
            ✕
          </button>
        </header>
        {abierta && children}
      </div>
    </dialog>
  );
}

/** useMutation + invalidación de las vistas del viaje. Los cambios de otros llegan por WebSocket. */
export function useAccion<A, R = unknown>(fn: (a: A) => Promise<R>, invalidar: (string | undefined)[][] = [], alTerminar?: (r: R) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      for (const k of invalidar) qc.invalidateQueries({ queryKey: k });
      alTerminar?.(r);
    },
  });
}
