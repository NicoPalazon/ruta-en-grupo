'use client';

import { Palitos } from '../../shared/marca';
import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { FormEvent, useEffect, useRef, useState } from 'react';
import { del, get, patch, post, put } from '../../shared/api';
import { aCentavos, aPesos, dinero, ETIQUETA_TIPO, haceCuanto } from '../../shared/formato';
import { SelectorUbicacion } from '../../shared/selector-ubicacion';
import type { Comentario, Decision, Encuesta, Propuesta, TipoPropuesta, UbicacionDto } from '../../shared/tipos';
import { Aviso, Boton, Campo, CampoTexto, Cargando, Estado, Hoja, Selector, useAccion, Vacio } from '../../shared/ui';
import { useViaje } from '../viajes/ViajeLayout';
import '../planificacion/organizacion.css';
import './decisiones.css';

const ESTADO_PROPUESTA: Record<string, { texto: string; tono: 'propuesto' | 'confirmado' | 'neutro' | 'cerrado' }> = {
  ABIERTA: { texto: 'Sin votación', tono: 'neutro' },
  EN_VOTACION: { texto: 'En votación', tono: 'propuesto' },
  DECIDIDA: { texto: 'Decidida', tono: 'confirmado' },
  DESCARTADA: { texto: 'Descartada', tono: 'cerrado' },
};

/** CU1: cada etapa tiene su vista; FastAPI conserva el estado y las reglas. */
export function Decidir() {
  const { viajeId, esOrg } = useViaje();
  const params = useSearchParams();
  const router = useRouter();
  const vistaParam = params.get('vista');
  const vista =
    vistaParam === 'propuestas' || vistaParam === 'resultados' ? vistaParam : 'votaciones';
  const base = `/viajes/${viajeId}/decidir`;
  const detalleRef = useRef<HTMLDivElement>(null);
  const listaRef = useRef<HTMLElement>(null);
  const [abriendoVotacion, setAbriendoVotacion] = useState(false);
  const propuestas = useQuery({
    queryKey: ['propuestas', viajeId],
    queryFn: () => get<Propuesta[]>(`/viajes/${viajeId}/propuestas`),
    enabled: vista === 'propuestas' || abriendoVotacion,
  });
  const encuestas = useQuery({
    queryKey: ['encuestas', viajeId],
    queryFn: () => get<Encuesta[]>(`/viajes/${viajeId}/encuestas`),
    enabled: vista === 'votaciones',
  });
  const decisiones = useQuery({
    queryKey: ['decisiones', viajeId],
    queryFn: () => get<Decision[]>(`/viajes/${viajeId}/decisiones`),
    enabled: vista === 'resultados',
  });
  const [proponiendo, setProponiendo] = useState(false);
  const [seleccion, setSeleccion] = useState<string[]>([]);

  const [filtro, setFiltro] = useState(params.has('propuesta') ? 'todas' : 'pendientes');
  const [tipo, setTipo] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const [estadoEncuesta, setEstadoEncuesta] = useState('pendientes');
  const lista = (propuestas.data ?? []).filter(
    (p) =>
      (filtro === 'todas' || p.estado === 'ABIERTA' || p.estado === 'EN_VOTACION') &&
      (!tipo || p.tipo === tipo) &&
      p.titulo.toLocaleLowerCase('es').includes(busqueda.toLocaleLowerCase('es')),
  );
  const elegidas = seleccion.filter((id) => propuestas.data?.some((p) => p.id === id && p.estado === 'ABIERTA'));
  const votaciones = (encuestas.data ?? []).filter(
    (e) => estadoEncuesta === 'todas' || e.estado !== 'CERRADA' || !e.resultadoAplicado,
  );
  const solicitada = params.get('votacion');
  const elegida = solicitada ? votaciones.find((e) => e.id === solicitada) : votaciones[0];
  const vigentes = decisiones.data?.filter((d) => d.estado === 'CONFIRMADA') ?? [];
  useEffect(() => {
    if (vista === 'votaciones' && encuestas.isSuccess && window.matchMedia('(max-width: 800px)').matches) {
      (solicitada ? detalleRef.current : listaRef.current)?.focus({ preventScroll: true });
    }
  }, [vista, solicitada, encuestas.isSuccess]);

  return (
    <div className="decisiones organizacion">
      <header className="decisiones-cabecera">
        <h2 className="solo-lector">Decisiones</h2>
        <div className="acciones"><Boton variante="secundario" onClick={() => setProponiendo(true)}>Nueva propuesta</Boton>{esOrg && <Boton onClick={() => setAbriendoVotacion(true)}>Nueva votación</Boton>}</div>
      </header>
      <nav className="seccion-vistas" aria-label="Vistas de Decisiones">
        {(['votaciones', 'propuestas', 'resultados'] as const).map((v) => (
          <Link key={v} href={`${base}?vista=${v}`} aria-current={vista === v ? 'page' : undefined}>
            {{ votaciones: 'Votaciones', propuestas: 'Propuestas', resultados: 'Resultados' }[v]}
          </Link>
        ))}
      </nav>

      {vista === 'votaciones' && (
        <>
          <div className="decisiones-filtros">
            <Selector
              etiqueta="Estado"
              value={estadoEncuesta}
              onChange={(e) => {
                setEstadoEncuesta(e.target.value);
                router.replace(`${base}?vista=votaciones`);
              }}
            >
              <option value="pendientes">Pendientes</option>
              <option value="todas">Todas</option>
            </Selector>
          </div>
          {encuestas.isPending ? (
            <Cargando texto="Consultando votaciones" />
          ) : encuestas.isError ? (
            <>
              <Aviso error={encuestas.error} />
              <Boton variante="secundario" onClick={() => encuestas.refetch()}>
                Reintentar
              </Boton>
            </>
          ) : !votaciones.length ? (
            <Vacio titulo="Sin votaciones">
              <p>
                {esOrg
                  ? 'Creá una votación Sí / No o elegí varias propuestas como alternativas.'
                  : 'Las votaciones que abra el organizador aparecerán acá.'}
              </p>
              <Link href={`${base}?vista=propuestas`}>Propuestas</Link>
            </Vacio>
          ) : (
            <div className={`votaciones-paneles ${solicitada ? 'votaciones-detalle-activo' : ''}`}>
              <nav className="votaciones-lista" aria-label="Votaciones" ref={listaRef} tabIndex={-1}>
                {votaciones.map((e) => (
                  <Link
                    key={e.id}
                    href={`${base}?vista=votaciones&votacion=${e.id}`}
                    aria-current={elegida?.id === e.id ? 'page' : undefined}
                  >
                    <span className="votaciones-pregunta">{e.pregunta}</span>
                    <span className="votaciones-meta">
                      {e.estado === 'ABIERTA'
                        ? e.miVoto
                          ? 'Votada'
                          : 'Sin responder'
                        : e.estado === 'EMPATADA'
                          ? 'Empatada'
                          : 'Cerrada'}{' '}
                      · {e.totalVotos} {e.totalVotos === 1 ? 'voto' : 'votos'}
                    </span>
                  </Link>
                ))}
              </nav>
              <div className="votaciones-contenido" ref={detalleRef} tabIndex={-1}>
                <Link className="votaciones-volver" href={`${base}?vista=votaciones`}>
                  Volver
                </Link>
                {elegida ? (
                  <DetalleVotacion key={elegida.id} e={elegida} alCerrar={() => setEstadoEncuesta('todas')} />
                ) : (
                  <Vacio titulo="Votación no disponible">
                    <p>Volvé a la lista y seleccioná una votación.</p>
                  </Vacio>
                )}
              </div>
            </div>
          )}
        </>
      )}

      {vista === 'propuestas' && (
        <section aria-label="Propuestas">
          <p className="tenue">Las propuestas son ideas para el viaje. Se aprueban mediante una votación Sí / No o entre alternativas.</p>
          <form className="decisiones-filtros" onSubmit={(e) => e.preventDefault()}>
            <Campo
              etiqueta="Buscar"
              type="search"
              placeholder="Propuesta"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
            />
            <Selector etiqueta="Tipo" value={tipo} onChange={(e) => setTipo(e.target.value)}>
              <option value="">Todos</option>
              {Object.entries(ETIQUETA_TIPO).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Selector>
            <Selector etiqueta="Estado" value={filtro} onChange={(e) => setFiltro(e.target.value)}>
              <option value="pendientes">Pendientes</option>
              <option value="todas">Todas</option>
            </Selector>
          </form>
          {propuestas.isPending ? (
            <Cargando texto="Consultando propuestas" />
          ) : propuestas.isError ? (
            <>
              <Aviso error={propuestas.error} />
              <Boton variante="secundario" onClick={() => propuestas.refetch()}>
                Reintentar
              </Boton>
            </>
          ) : lista.length === 0 ? (
            <Vacio titulo="Sin propuestas">
              <p>No hay propuestas con los filtros seleccionados.</p>
            </Vacio>
          ) : (
            <ul className="lista">
              {lista.map((p) => (
                <FilaPropuesta
                  key={p.id}
                  p={p}
                  alVotar={esOrg && p.estado === 'ABIERTA' ? () => { setSeleccion([p.id]); setAbriendoVotacion(true); } : undefined}
                />
              ))}
            </ul>
          )}
        </section>
      )}

      {vista === 'resultados' && (
        <section aria-label="Resultados">
          {decisiones.isPending ? (
            <Cargando texto="Consultando resultados" />
          ) : decisiones.isError ? (
            <>
              <Aviso error={decisiones.error} />
              <Boton variante="secundario" onClick={() => decisiones.refetch()}>
                Reintentar
              </Boton>
            </>
          ) : vigentes.length === 0 ? (
            <Vacio titulo="Sin resultados">
              <p>Las decisiones confirmadas aparecerán acá.</p>
            </Vacio>
          ) : (
            <ul className="lista">
              {vigentes.map((d) => (
                <FilaDecision key={d.id} d={d} />
              ))}
            </ul>
          )}
        </section>
      )}

      <Hoja abierta={proponiendo} alCerrar={() => setProponiendo(false)} titulo="Nueva propuesta">
        <NuevaPropuesta
          alTerminar={() => {
            setProponiendo(false);
            router.push(`${base}?vista=propuestas`);
          }}
        />
      </Hoja>
      <Hoja abierta={abriendoVotacion} alCerrar={() => setAbriendoVotacion(false)} titulo="Nueva votación">
        <NuevaVotacion
          iniciales={elegidas}
          propuestas={propuestas.data?.filter((p) => p.estado === 'ABIERTA') ?? []}
          alTerminar={() => {
            setAbriendoVotacion(false);
            setSeleccion([]);
            router.push(`${base}?vista=votaciones`);
          }}
        />
      </Hoja>
    </div>
  );
}

function DetalleVotacion({ e, alCerrar }: { e: Encuesta; alCerrar: () => void }) {
  const { viajeId, esOrg } = useViaje();
  const [respuesta, setRespuesta] = useState<string[]>(e.misVotos);
  const k = [['encuestas', viajeId], ['propuestas', viajeId], ['decisiones', viajeId], ['itinerario', viajeId], ['agenda', viajeId], ['mapa', viajeId]];
  const votar = useAccion(() => put(`/viajes/${viajeId}/encuestas/${e.id}/voto`, { opcionIds: respuesta }), k);
  const retirar = useAccion(() => del(`/viajes/${viajeId}/encuestas/${e.id}/voto`), k, () => setRespuesta([]));
  const cerrar = useAccion(() => post(`/viajes/${viajeId}/encuestas/${e.id}/cerrar`), k, alCerrar);
  const desempatar = useAccion((opcionId: string) => post(`/viajes/${viajeId}/encuestas/${e.id}/desempatar`, { opcionId }), k, alCerrar);
  const aplicar = useAccion(() => post(`/viajes/${viajeId}/decisiones`, { propuestaId: e.propuestaGanadoraId, encuestaId: e.id }), k);
  const ganadora = e.opciones.find((o) => o.id === e.opcionGanadoraId);
  return <article className="votacion-detalle">
    <header><span className="votacion-estado">{e.estado === 'ABIERTA' ? 'Abierta' : e.estado === 'EMPATADA' ? 'Empatada' : 'Cerrada'}</span>
      <h3>{e.pregunta}</h3><p className="votacion-meta">{e.totalVotos} personas respondieron{e.fechaCierre && ` · Cierre: ${new Date(e.fechaCierre).toLocaleString('es-AR')}`}</p></header>
    <form onSubmit={(ev) => { ev.preventDefault(); votar.mutate(undefined); }}>
      <fieldset className="votacion-respuestas"><legend>{e.modoRespuesta === 'MULTIPLE' ? 'Podés elegir varias respuestas' : 'Elegí una respuesta'}</legend>
        {e.opciones.map((o) => <div key={o.id} className="votacion-respuesta">
          <label><input type={e.modoRespuesta === 'MULTIPLE' ? 'checkbox' : 'radio'} name={`respuesta-${e.id}`} value={o.id}
            checked={respuesta.includes(o.id)} disabled={e.estado !== 'ABIERTA' || votar.isPending}
            onChange={() => setRespuesta((prev) => e.modoRespuesta === 'UNICA' ? [o.id] : prev.includes(o.id) ? prev.filter((id) => id !== o.id) : [...prev, o.id])} />
            <span>{o.titulo}</span><small><Palitos cantidad={o.votos} />{o.votos} {o.votos === 1 ? 'voto' : 'votos'}{e.misVotos.includes(o.id) && ' · Tu respuesta'}{e.opcionGanadoraId === o.id && ' · Ganadora'}</small></label>
          {esOrg && e.estado === 'EMPATADA' && e.opcionesEmpatadas.includes(o.id) && <Boton variante="secundario" type="button" disabled={desempatar.isPending} onClick={() => desempatar.mutate(o.id)}>Desempatar: {o.titulo}</Boton>}
        </div>)}
      </fieldset>
      {e.estado === 'ABIERTA' && <div className="acciones"><Boton type="submit" disabled={!respuesta.length || votar.isPending}>Guardar respuesta</Boton>
        {!!e.misVotos.length && <Boton variante="fantasma" type="button" onClick={() => retirar.mutate(undefined)} disabled={retirar.isPending}>Retirar respuesta</Boton>}</div>}
    </form>
    {votar.isSuccess && <p role="status">Respuesta guardada. Podés modificarla hasta el cierre.</p>}
    {e.estado === 'CERRADA' && e.resultadoAplicado && <p role="status">Resultado aplicado: {ganadora?.titulo}.{ganadora?.efecto === 'RECHAZAR' ? ' La propuesta fue descartada.' : e.decisionId ? ' La propuesta fue aprobada.' : ' La aprobación ya no está vigente.'}</p>}
    {e.estado === 'EMPATADA' && <p className="tenue">El organizador debe elegir una de las opciones empatadas.</p>}
    <Aviso error={votar.error ?? retirar.error ?? cerrar.error ?? desempatar.error ?? aplicar.error} />
    {esOrg && e.estado === 'ABIERTA' && <Boton variante="secundario" disabled={cerrar.isPending} onClick={() => confirm('¿Cerrar la votación y aplicar el resultado?') && cerrar.mutate(undefined)}>Cerrar votación</Boton>}
    {esOrg && e.estado === 'CERRADA' && !e.resultadoAplicado && e.propuestaGanadoraId && <Boton onClick={() => aplicar.mutate(undefined)}>Aplicar resultado anterior</Boton>}
  </article>;
}

function FilaPropuesta({ p, alVotar }: { p: Propuesta; alVotar?: () => void }) {
  const { viajeId, esOrg, yoId, nombre, viaje } = useViaje();
  const solicitada = useSearchParams().get('propuesta') === p.id;
  const [abierta, setAbierta] = useState(solicitada);
  const [editando, setEditando] = useState(false);
  useEffect(() => {
    if (solicitada) document.getElementById('propuesta-' + p.id)?.scrollIntoView();
  }, [solicitada, p.id]);
  const est = ESTADO_PROPUESTA[p.estado];
  const k = [
    ['propuestas', viajeId],
    ['decisiones', viajeId],
    ['mapa', viajeId],
  ];
  const descartar = useAccion(() => post(`/viajes/${viajeId}/propuestas/${p.id}/descartar`), k);

  return (
    <li id={`propuesta-${p.id}`} className={`fila fila-${est.tono} fila-expandible`}>
      <div className="fila-principal">
        <button className="fila-titulo enlace-fila" aria-expanded={abierta} onClick={() => setAbierta(!abierta)}>
          <span>{p.titulo}</span>
          <small>
            {ETIQUETA_TIPO[p.tipo]}
            {p.costoEstimado != null && `, ${dinero(p.costoEstimado, viaje.monedaBase)}`}
            {p.ubicacion && `, ${p.ubicacion.nombre}`}
          </small>
        </button>
        <Estado tono={est.tono}>{est.texto}</Estado>
      </div>
      {abierta && (
        <div className="fila-detalle">
          <p>{p.resumen}</p>
          {p.descripcion && <p>{p.descripcion}</p>}
          {p.enlaceReferencia && (
            <p>
              <a href={p.enlaceReferencia} target="_blank" rel="noreferrer">
                Ver el enlace
              </a>
            </p>
          )}
          <p className="tenue">
            Propuso {nombre(p.autorMiembroId)}, {haceCuanto(p.fechaCreacion)}
          </p>
          <Aviso error={descartar.error} />
          <div className="acciones">
            {alVotar && (
              <Boton variante="secundario" onClick={alVotar}>
                Crear votación
              </Boton>
            )}
            {(esOrg || p.autorMiembroId === yoId) && p.estado === 'ABIERTA' && (
              <Boton variante="fantasma" onClick={() => descartar.mutate(undefined)}>
                Descartar
              </Boton>
            )}
          </div>
          {p.autorMiembroId === yoId && ['ABIERTA', 'EN_VOTACION'].includes(p.estado) && (
            <Boton variante="secundario" onClick={() => setEditando(true)}>Editar propuesta</Boton>
          )}
          <Hoja abierta={editando} alCerrar={() => setEditando(false)} titulo="Editar propuesta">
            {editando && <NuevaPropuesta inicial={p} alTerminar={() => setEditando(false)} />}
          </Hoja>
          {p.tipo === 'TRANSPORTE' && <>
            {p.datos.fechaHoraSalida && <p>Salida: {String(p.datos.fechaHoraSalida).replace('T', ' ')}</p>}
            {p.datos.fechaHoraLlegada && <p>Llegada: {String(p.datos.fechaHoraLlegada).replace('T', ' ')}</p>}
            {typeof p.datos.precioPorPersona === 'number' && <p>Precio por persona: {dinero(p.datos.precioPorPersona, viaje.monedaBase)}</p>}
          </>}
          <Comentarios objetivoTipo="PROPUESTA" objetivoId={p.id} />
        </div>
      )}
    </li>
  );
}

function FilaDecision({ d }: { d: Decision }) {
  const { viajeId, esOrg } = useViaje();
  const aplicarFechas = useAccion(() => post(`/viajes/${viajeId}/decisiones/${d.id}/aplicar-fechas`),
    [['viaje', viajeId], ['viajes'], ['itinerario', viajeId], ['agenda', viajeId]]);
  const reabrir = useAccion(
    () => post(`/viajes/${viajeId}/decisiones/${d.id}/reabrir`),
    [
      ['itinerario', viajeId], ['mapa', viajeId], ['agenda', viajeId],
      ['decisiones', viajeId],
      ['encuestas', viajeId],
      ['propuestas', viajeId],
    ],
  );
  return (
    <li className="fila fila-confirmado">
      <span className="fila-titulo">
        <span>{d.propuesta?.titulo ?? d.asunto}</span>
        <small>{d.propuesta?.resumen}</small>
      </span>
      {esOrg && (
        <Boton
          variante="fantasma"
          onClick={() =>
            confirm('¿Reabrir esta decisión? La votación vuelve a abrirse con los votos que tenía.') &&
            reabrir.mutate(undefined)
          }
        >
          Reabrir
        </Boton>
      )}
      {esOrg && d.propuesta?.tipo === 'FECHAS' && <Boton disabled={aplicarFechas.isPending} onClick={() => aplicarFechas.mutate(undefined)}>Usar estas fechas</Boton>}
      {aplicarFechas.isSuccess && <small role="status">Período actualizado</small>}
      <Aviso error={aplicarFechas.error ?? reabrir.error} />
    </li>
  );
}

export function Comentarios({
  objetivoTipo,
  objetivoId,
}: {
  objetivoTipo: 'PROPUESTA' | 'ACTIVIDAD' | 'GASTO';
  objetivoId: string;
}) {
  const { viajeId, nombre, yoId, esOrg } = useViaje();
  const q = useQuery({
    queryKey: ['comentarios', viajeId, objetivoId],
    queryFn: () =>
      get<Comentario[]>(`/viajes/${viajeId}/comentarios?objetivoTipo=${objetivoTipo}&objetivoId=${objetivoId}`),
  });
  const [texto, setTexto] = useState('');
  const k = [['comentarios', viajeId, objetivoId]];
  const enviar = useAccion(
    (t: string) => post(`/viajes/${viajeId}/comentarios`, { objetivoTipo, objetivoId, texto: t }),
    k,
    () => setTexto(''),
  );
  const borrar = useAccion((id: string) => del(`/viajes/${viajeId}/comentarios/${id}`), k);
  return (
    <div className="comentarios">
      {q.data?.map((c) => (
        <p key={c.id} className="comentario">
          <strong>{nombre(c.autorMiembroId)}</strong> {c.texto}{' '}
          <small className="tenue">{haceCuanto(c.fechaHora)}</small>
          {(c.autorMiembroId === yoId || esOrg) && (
            <button className="enlace" onClick={() => borrar.mutate(c.id)}>
              Borrar
            </button>
          )}
        </p>
      ))}
      <form
        className="comentar"
        onSubmit={(e) => {
          e.preventDefault();
          if (texto.trim()) enviar.mutate(texto);
        }}
      >
        <input
          aria-label="Escribir un comentario"
          placeholder="Escribí un comentario"
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
        <Boton variante="secundario" type="submit" disabled={!texto.trim() || enviar.isPending}>
          Comentar
        </Boton>
      </form>
      <Aviso error={enviar.error} />
    </div>
  );
}

function NuevaVotacion({ iniciales, propuestas, alTerminar }: { iniciales: string[]; propuestas: Propuesta[]; alTerminar: () => void }) {
  const { viajeId } = useViaje();
  const [formato, setFormato] = useState<'BINARIA' | 'ALTERNATIVAS'>('BINARIA');
  const [ids, setIds] = useState<string[]>(iniciales);
  const [modo, setModo] = useState('UNICA');
  const [pregunta, setPregunta] = useState(iniciales.length ? `¿Aprobamos ${propuestas.find((p) => p.id === iniciales[0])?.titulo ?? 'esta propuesta'}?` : '');
  const [cierre, setCierre] = useState('');
  const abrir = useAccion(() => post(`/viajes/${viajeId}/encuestas`, { pregunta, propuestaIds: ids, modoRespuesta: formato === 'BINARIA' ? 'UNICA' : modo,
    fechaCierre: cierre ? new Date(cierre).toISOString() : null }), [['encuestas', viajeId], ['propuestas', viajeId]], alTerminar);
  return <form className="pila" onSubmit={(e) => { e.preventDefault(); abrir.mutate(undefined); }}>
    <Selector etiqueta="Formato" value={formato} onChange={(e) => { setFormato(e.target.value as typeof formato); setIds([]); }}>
      <option value="BINARIA">Sí / No</option><option value="ALTERNATIVAS">Alternativas</option></Selector>
    {formato === 'BINARIA' ? <Selector etiqueta="Propuesta" required value={ids[0] ?? ''} onChange={(e) => setIds([e.target.value])}>
      <option value="">Elegí una propuesta</option>{propuestas.map((p) => <option key={p.id} value={p.id}>{p.titulo}</option>)}</Selector>
      : <><fieldset className="votacion-respuestas"><legend>Alternativas (al menos dos)</legend>{propuestas.map((p) => <label key={p.id} className="votacion-respuesta"><input type="checkbox" checked={ids.includes(p.id)} onChange={() => setIds((s) => s.includes(p.id) ? s.filter((id) => id !== p.id) : [...s, p.id])} />{p.titulo}</label>)}</fieldset>
        <Selector etiqueta="Respuestas por persona" value={modo} onChange={(e) => setModo(e.target.value)}><option value="UNICA">Una</option><option value="MULTIPLE">Varias</option></Selector></>}
    <Campo etiqueta="Pregunta" required value={pregunta} onChange={(e) => setPregunta(e.target.value)} />
    <Campo etiqueta="Cierre automático (opcional)" type="datetime-local" value={cierre} onChange={(e) => setCierre(e.target.value)} />
    <p className="tenue">Al cerrar se aplica una ganadora. En Sí / No, No descarta la propuesta. Los empates los resuelve el organizador.</p>
    <Aviso error={abrir.error} /><Boton type="submit" disabled={abrir.isPending || ids.length < (formato === 'BINARIA' ? 1 : 2)}>Abrir votación</Boton>
  </form>;
}

const ES_LUGAR: TipoPropuesta[] = ['DESTINO', 'ALOJAMIENTO', 'ACTIVIDAD'];

function NuevaPropuesta({ inicial, alTerminar }: { inicial?: Propuesta; alTerminar: () => void }) {
  const { viajeId, viaje, esOrg } = useViaje();
  const [tipo, setTipo] = useState<TipoPropuesta>(inicial?.tipo ?? 'ACTIVIDAD');
  const [f, setF] = useState({ titulo: inicial?.titulo ?? '', descripcion: inicial?.descripcion ?? '', enlace: inicial?.enlaceReferencia ?? '', costo: aPesos(inicial?.costoEstimado) });
  const [datos, setDatos] = useState<Record<string, string>>(() => Object.fromEntries(
    Object.entries(inicial?.datos ?? {}).map(([k, v]) => [k, k === 'precioPorPersona' && typeof v === 'number' ? aPesos(v) : String(v ?? '')])
  ));
  const [ubicacion, setUbicacion] = useState<UbicacionDto | null>(inicial?.ubicacion ?? null);
  const [errorLocal, setErrorLocal] = useState<string | null>(null);
  const crear = useAccion(
    (b: unknown) => inicial ? patch(`/viajes/${viajeId}/propuestas/${inicial.id}`, b) : post(`/viajes/${viajeId}/propuestas`, b),
    [
      ['propuestas', viajeId],
      ['mapa', viajeId],
    ],
    alTerminar,
  );
  const d = (k: string) => ({
    value: datos[k] ?? '',
    onChange: (e: { target: { value: string } }) => setDatos({ ...datos, [k]: e.target.value }),
  });

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    setErrorLocal(null);
    const costo = f.costo ? aCentavos(f.costo) : null;
    if (f.costo && costo == null) return setErrorLocal('El costo estimado no es un número válido.');
    const num = (k: string) => (datos[k] ? Number(datos[k]) : undefined);
    const plata = (k: string) => (datos[k] ? (aCentavos(datos[k]) ?? undefined) : undefined);
    const porTipo: Record<TipoPropuesta, Record<string, unknown>> = {
      DESTINO: { nombreDestino: datos.nombreDestino || undefined },
      ALOJAMIENTO: {
        capacidad: num('capacidad'),
        cantidadNoches: num('cantidadNoches'),
        precioTotal: costo ?? undefined,
      },
      ACTIVIDAD: { categoria: datos.categoria || undefined, duracionEstimadaMin: num('duracionEstimadaMin'), fecha: datos.fecha || undefined, horaInicio: datos.horaInicio || undefined },
      TRANSPORTE: {
        fechaHoraSalida: datos.fechaHoraSalida || undefined,
        fechaHoraLlegada: datos.fechaHoraLlegada || undefined,
        origen: datos.origen || undefined,
        destino: datos.destino || undefined,
        precioPorPersona: plata('precioPorPersona'),
      },
      FECHAS: { desde: datos.desde, hasta: datos.hasta },
    };
    crear.mutate({
      ...(inicial ? {} : { tipo }),
      titulo: f.titulo,
      descripcion: f.descripcion || null,
      enlaceReferencia: f.enlace || null,
      costoEstimado: costo,
      ubicacion: ES_LUGAR.includes(tipo) ? ubicacion : null,
      datos: { ...inicial?.datos, ...porTipo[tipo] },
    });
  };

  return (
    <form className="pila" onSubmit={enviar}>
      <div className="segmentos segmentos-anchos" role="radiogroup" aria-label="Tipo de propuesta">
        {(Object.keys(ETIQUETA_TIPO) as TipoPropuesta[]).map((t) => (
          <button type="button" disabled={!!inicial} key={t} role="radio" aria-checked={tipo === t} onClick={() => setTipo(t)}>
            {ETIQUETA_TIPO[t]}
          </button>
        ))}
      </div>
      <Campo
        etiqueta="Título"
        required
        placeholder={tipo === 'FECHAS' ? 'Ej.: Fin de semana largo de febrero' : 'Ej.: Cerro Catedral'}
        value={f.titulo}
        onChange={(e) => setF({ ...f, titulo: e.target.value })}
      />
      {tipo === 'DESTINO' && (
        <Campo etiqueta="Destino" placeholder="Ej.: San Martín de los Andes" {...d('nombreDestino')} />
      )}
      {tipo === 'ALOJAMIENTO' && (
        <div className="dos-columnas">
          <Campo etiqueta="Noches" type="number" min={1} {...d('cantidadNoches')} />
          <Campo etiqueta="Capacidad (personas)" type="number" min={1} {...d('capacidad')} />
        </div>
      )}
      {tipo === 'ACTIVIDAD' && (
        <div className="dos-columnas">
          <Selector etiqueta="Categoría" {...d('categoria')}>
            <option value="">Sin categoría</option>
            <option value="PASEO">Paseo</option>
            <option value="RESTAURANTE">Restaurante</option>
            <option value="MUSEO">Museo</option>
            <option value="NOCTURNA">Salida nocturna</option>
            <option value="ACTIVIDAD">Actividad</option>
          </Selector>
          <Campo etiqueta="Duración estimada (min)" type="number" min={5} step={5} {...d('duracionEstimadaMin')} />
        </div>
      )}
      {tipo === 'ACTIVIDAD' && <div className="dos-columnas">
        <Campo etiqueta="Día (opcional)" type="date" min={viaje.fechaInicio ?? undefined} max={viaje.fechaFin ?? undefined} required={!!datos.horaInicio} {...d('fecha')} />
        <Campo etiqueta="Hora (opcional)" type="time" required={!!datos.fecha} {...d('horaInicio')} />
        <p className="ayuda">Sin día y hora, al aprobarse aparecerá en Por programar.</p>
      </div>}
      {tipo === 'TRANSPORTE' && (
        <div className="tres-columnas">
          <Campo etiqueta="Salida" type="datetime-local" {...d('fechaHoraSalida')} />
          <Campo etiqueta="Llegada" type="datetime-local" min={datos.fechaHoraSalida || undefined} {...d('fechaHoraLlegada')} />
          <Campo etiqueta="Origen" {...d('origen')} />
          <Campo etiqueta="Destino" {...d('destino')} />
          <Campo etiqueta="Precio por persona" inputMode="decimal" {...d('precioPorPersona')} />
        </div>
      )}
      {tipo === 'FECHAS' && (
        <div className="dos-columnas">
          <Campo etiqueta="Desde" type="date" required {...d('desde')} />
          <Campo etiqueta="Hasta" type="date" required min={datos.desde} {...d('hasta')} />
        </div>
      )}
      <Campo
        etiqueta={
          tipo === 'ALOJAMIENTO' ? `Precio total (${viaje.monedaBase})` : `Costo estimado (${viaje.monedaBase})`
        }
        inputMode="decimal"
        placeholder="Ej.: 45.000"
        value={f.costo}
        onChange={(e) => setF({ ...f, costo: e.target.value })}
      />
      <Campo
        etiqueta="Enlace"
        type="url"
        placeholder="https://"
        value={f.enlace}
        onChange={(e) => setF({ ...f, enlace: e.target.value })}
      />
      <CampoTexto
        etiqueta="Comentario para el grupo"
        value={f.descripcion}
        onChange={(e) => setF({ ...f, descripcion: e.target.value })}
      />
      {ES_LUGAR.includes(tipo) && <SelectorUbicacion viajeId={viajeId} puedeEditar={esOrg} valor={ubicacion} alCambiar={setUbicacion} />}
      <Aviso error={errorLocal ?? crear.error} />
      <Boton type="submit" disabled={crear.isPending}>
        {inicial ? 'Guardar cambios' : 'Publicar propuesta'}
      </Boton>
    </form>
  );
}
