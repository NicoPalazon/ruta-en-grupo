'use client';

import { FormEvent, useState } from 'react';
import { useSesion } from '../../shared/sesion';
import { Aviso, Avatar, Boton, Campo } from '../../shared/ui';
import { CuentaLayout } from './CuentaLayout';
import { TituloSeccion } from '../../shared/marca';

export function Perfil() {
  const { usuario, actualizarPerfil, salir } = useSesion();
  const [nombre, setNombre] = useState(usuario?.nombre ?? '');
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [guardado, setGuardado] = useState(false);
  const [olvidando, setOlvidando] = useState(false);
  const [errorDispositivo, setErrorDispositivo] = useState<unknown>(null);
  async function guardar(e: FormEvent) {
    e.preventDefault(); setError(null); setGuardado(false); setGuardando(true);
    try { await actualizarPerfil(nombre); setNombre(nombre.trim()); setGuardado(true); }
    catch (err) { setError(err); }
    finally { setGuardando(false); }
  }
  return <CuentaLayout>
    <TituloSeccion etiqueta="Tu cuenta" palabra="perfil" bajada="Tus datos se usan en todos los viajes." />
    <section className="perfil-panel" aria-labelledby="datos-personales">
      <Avatar nombre={usuario?.nombre ?? 'Usuario'} tam={56} />
      <div><h2 id="datos-personales">Datos personales</h2><p className="tenue">El grupo te reconoce por este nombre.</p></div>
      <form className="pila" onSubmit={guardar}>
        <Campo etiqueta="Nombre" autoComplete="name" required maxLength={100} value={nombre} onChange={(e) => { setNombre(e.target.value); setGuardado(false); }} />
        <Campo etiqueta="Email" type="email" value={usuario?.email ?? ''} readOnly ayuda="Es el email con el que ingresás." />
        <Aviso error={error} />
        {guardado && <p role="status" className="perfil-guardado">Cambios guardados.</p>}
        <div><Boton type="submit" disabled={guardando || !nombre.trim() || nombre.trim() === usuario?.nombre}>{guardando ? 'Guardando…' : 'Guardar cambios'}</Boton></div>
      </form>
    </section>
    <section className="pila" aria-labelledby="dispositivo-actual">
      <h2 id="dispositivo-actual">Este dispositivo</h2>
      <p className="tenue">Olvidalo si usaste un navegador compartido.</p>
      <div><Boton variante="secundario" disabled={olvidando} onClick={async () => {
        setErrorDispositivo(null);
        setOlvidando(true);
        try {
          await salir('/ingresar', true);
        } catch (e) {
          setErrorDispositivo(e);
          setOlvidando(false);
        }
      }}>Cerrar sesión y olvidar este dispositivo</Boton></div>
      <Aviso error={errorDispositivo} />
    </section>
  </CuentaLayout>;
}
