'use client';

import { FormEvent, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { BotonModo, Marca } from '../../shared/marca';
import { useSesion } from '../../shared/sesion';
import { ApiError, apiTipada, datos } from '../../shared/api';
import { Aviso, Boton, Campo } from '../../shared/ui';
import './cuenta.css';

export function Acceso() {
  const { usuario, cargando, reemplazada, ingresar, registrarse, activar, confirmarCambio, cancelarCambio } = useSesion();
  const params = useSearchParams();
  const destino = params.get('volver') || '/';
  const volver = destino.startsWith('/') && !destino.startsWith('//') && !destino.includes('\\') ? destino : '/';
  const modo = params.get('modo') === 'registro' ? 'registro' : 'ingresar';
  const enlaceModo = (registro: boolean) => `/ingresar?${new URLSearchParams({ ...(registro ? { modo: 'registro' } : {}), volver, ...(params.get('email') ? { email: params.get('email')! } : {}) })}`;
  const [nombre, setNombre] = useState('');
  const [email, setEmail] = useState(params.get('email') ?? '');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [enviando, setEnviando] = useState(false);
  const [pendiente, setPendiente] = useState(false);
  const [recordar, setRecordar] = useState(false);
  const [dispositivo, setDispositivo] = useState(false);
  const [desplazada, setDesplazada] = useState(false);

  useEffect(() => {
    let vigente = true;
    void datos(apiTipada.GET('/api/v1/auth/estado')).then((estado) => {
      if (!vigente) return;
      setDispositivo(estado.dispositivoRecordado);
      setDesplazada(estado.sesion === 'reemplazada');
    }).catch(() => {});
    return () => { vigente = false; };
  }, []);

  useEffect(() => { setPassword(''); setError(null); }, [modo]);

  useEffect(() => {
    if (!usuario) return;
    // La cookie cambió en FastAPI. Pedir el documento con ella evita reutilizar
    // la redirección que Next pudo precargar cuando la visita era anónima.
    const url = new URL(window.location.origin + volver);
    window.location.replace(url.pathname.replace(/\/$/, '') === '/ingresar' ? '/' : url.href);
  }, [usuario, volver]);
  if (usuario) return <p className="cargando" role="status">Abriendo tu cuenta…</p>;

  const ejecutar = async (accion: () => Promise<void>) => {
    setError(null);
    setEnviando(true);
    try {
      await accion();
    } catch (err) {
      if (err instanceof ApiError && err.code === 'SESSION_ACTIVE_ELSEWHERE') {
        setPendiente(true);
        setPassword('');
      } else {
        if (err instanceof ApiError && ['IDENTIDAD_INTENTO_INVALIDO', 'IDENTIDAD_INTENTO_SUPERADO'].includes(err.code)) setPendiente(false);
        setError(err);
      }
    } finally {
      setEnviando(false);
    }
  };

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    void ejecutar(() => modo === 'ingresar' ? ingresar(email, password, recordar) : registrarse(nombre, email, password, recordar));
  };

  return (
    <div className="acceso-cuenta">
      <header>
        <Marca tam={26} />
        <nav aria-label="Acceso a la cuenta">
          <BotonModo />
          <Link className={`boton ${modo === 'ingresar' ? 'boton-secundario' : 'boton-fantasma'}`} aria-current={modo === 'ingresar' ? 'page' : undefined} href={enlaceModo(false)}>Ingresar</Link>
          <Link className={`boton ${modo === 'registro' ? 'boton-secundario' : 'boton-primario'}`} aria-current={modo === 'registro' ? 'page' : undefined} href={enlaceModo(true)}>Crear cuenta</Link>
        </nav>
      </header>
      <main className="acceso-form">
        <header><span className="etiqueta-v2"><span className="cuadradito" aria-hidden="true" />Ruta en grupo</span><h1 className="palabra-v2 acceso-palabra">{modo === 'ingresar' ? 'hola' : 'sumate'}<span className="punto">.</span><span className="solo-lector"> {modo === 'ingresar' ? 'Ingresar' : 'Crear cuenta'}</span></h1>
        <p className="bajada">{modo === 'ingresar' ? 'Accedé a tus viajes.' : 'Registrate para crear un viaje o sumarte a tu grupo.'}</p></header>
        {(reemplazada || desplazada) && !pendiente && <p role="status">Tu sesión se abrió en otro dispositivo.</p>}
        {pendiente ? (
          <section className="pila" aria-labelledby="cambio-sesion">
            <h2 id="cambio-sesion">Ya tenés una sesión activa</h2>
            <p>Si continuás acá, se cerrará la sesión del otro dispositivo.</p>
            <Aviso error={error} />
            <Boton disabled={enviando} onClick={() => void ejecutar(confirmarCambio)}>Continuar acá</Boton>
            <Boton variante="secundario" disabled={enviando} onClick={() => void ejecutar(async () => {
              await cancelarCambio();
              setPendiente(false);
            })}>Cancelar</Boton>
          </section>
        ) : (
          <>
            {modo === 'ingresar' && dispositivo && (
              <Boton variante="secundario" disabled={enviando || cargando} onClick={() => void ejecutar(activar)}>
                Ingresar con este dispositivo
              </Boton>
            )}
            <form onSubmit={enviar} className="pila">
              {modo === 'registro' && <Campo etiqueta="Nombre" autoComplete="name" required maxLength={100} value={nombre} onChange={(e) => setNombre(e.target.value)} />}
              <Campo etiqueta="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              <Campo
                etiqueta="Contraseña"
                type="password"
                autoComplete={modo === 'ingresar' ? 'current-password' : 'new-password'}
                minLength={modo === 'registro' ? 8 : undefined}
                ayuda={modo === 'registro' ? 'Al menos 8 caracteres.' : undefined}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <label className="casilla"><input type="checkbox" checked={recordar} onChange={(e) => setRecordar(e.target.checked)} /> Recordar este dispositivo</label>
              <Aviso error={error} />
              <Boton type="submit" disabled={enviando || cargando}>
                {enviando ? 'Procesando…' : modo === 'ingresar' ? 'Ingresar' : 'Crear cuenta'}
              </Boton>
            </form>
          </>
        )}
        <p className="acceso-cambio">
          {modo === 'ingresar' ? '¿Primera vez?' : '¿Ya tenés cuenta?'}{' '}
          <Link className="enlace" href={enlaceModo(modo === 'ingresar')}>
            {modo === 'ingresar' ? 'Crear una cuenta' : 'Ingresar'}
          </Link>
        </p>
      </main>
    </div>
  );
}
