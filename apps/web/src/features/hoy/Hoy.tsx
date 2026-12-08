'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import type { ReactNode } from 'react';
import { get } from '../../shared/api';
import { dinero, duracion, fechaLarga, horaFin, hoyEn, rangoFechas } from '../../shared/formato';
import type { Encuesta, Itinerario, Saldos, Tarea } from '../../shared/tipos';
import { Aviso } from '../../shared/ui';
import { useViaje } from '../viajes/ViajeLayout';
import './resumen.css';

/** Resumen del viaje: presenta consultas de la API, sin recalcular reglas del negocio. */
export function Hoy() {
  const { viajeId, viaje, yoId, esOrg } = useViaje();
  const it = useQuery({
    queryKey: ['itinerario', viajeId],
    queryFn: () => get<Itinerario>(`/viajes/${viajeId}/itinerario`),
  });
  const encuestas = useQuery({
    queryKey: ['encuestas', viajeId],
    queryFn: () => get<Encuesta[]>(`/viajes/${viajeId}/encuestas`),
  });
  const tareas = useQuery({ queryKey: ['tareas', viajeId], queryFn: () => get<Tarea[]>(`/viajes/${viajeId}/tareas`) });
  const saldos = useQuery({ queryKey: ['saldos', viajeId], queryFn: () => get<Saldos>(`/viajes/${viajeId}/saldos`) });

  const base = `/viajes/${viajeId}`;
  const hoy = hoyEn(viaje.zonaHoraria);
  const dias = it.data?.dias.map(d => ({ ...d, actividades: d.actividades.filter(a => a.miParticipacion === 'CONFIRMADA') })).filter(d => d.actividades.length).sort((a, b) => a.fecha.localeCompare(b.fecha)) ?? [];
  const ahora = new Date().toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: viaje.zonaHoraria,
  });
  const diaDeHoy = dias.find(d => d.fecha === hoy);
  const proximaHoy = diaDeHoy?.actividades.find(a => a.horaInicio >= ahora);
  const siguienteDia = dias.find(d => d.fecha > hoy);
  const delDia = proximaHoy ? diaDeHoy : siguienteDia ?? diaDeHoy;
  const esHoy = delDia?.fecha === hoy;
  const proxima = proximaHoy ?? siguienteDia?.actividades[0];
  const sinVotar = encuestas.data?.filter((e) => e.estado === 'ABIERTA' && !e.miVoto) ?? [];
  const misTareas = tareas.data?.filter((t) => t.responsableId === yoId && t.estado !== 'COMPLETADA') ?? [];
  const miSaldo = saldos.data?.saldos.find((s) => s.miembroId === yoId)?.saldo;
  const totalActividades = it.data?.dias.reduce((total, dia) => total + dia.actividades.length, 0) ?? 0;
  const consultas = [it, encuestas, tareas, saldos];
  const hayError = consultas.some((q) => q.isError);

  return (
    <div className="resumen-viaje">
      <div className="resumen-presentacion">
        <div>
          <h2 className="solo-lector">{viaje.nombre}</h2>
          <p className="resumen-descripcion">
            {viaje.descripcion || 'Los planes, las decisiones y las cuentas del grupo, en un solo lugar.'}
          </p>
          <div className="resumen-metadatos">
            <span>{rangoFechas(viaje.fechaInicio, viaje.fechaFin)}</span>
            <span>
              {viaje.miembros.length} {viaje.miembros.length === 1 ? 'integrante' : 'integrantes'}
            </span>
            <span>Moneda: {viaje.monedaBase}</span>
          </div>
        </div>
        <Link className="resumen-boton" href={`${base}/itinerario`}>
          Ver itinerario <Flecha />
        </Link>
      </div>

      <dl className="resumen-cifras" aria-label="Resumen del viaje">
        <Dato
          titulo="Actividades en agenda"
          valor={it.isPending ? '…' : it.isError ? '—' : totalActividades}
          detalle="En el itinerario del grupo"
        />
        <Dato
          titulo="Votaciones pendientes"
          valor={encuestas.isPending ? '…' : encuestas.isError ? '—' : sinVotar.length}
          detalle="Todavía podés participar"
        />
        <Dato
          titulo="Tus tareas abiertas"
          valor={tareas.isPending ? '…' : tareas.isError ? '—' : misTareas.length}
          detalle="Asignadas a vos"
        />
      </dl>

      {hayError && (
        <div className="resumen-error" role="alert">
          <p>No pudimos actualizar parte del resumen. Podés seguir usando las demás secciones.</p>
          <button
            type="button"
            className="resumen-enlace"
            onClick={() =>
              consultas
                .filter((q) => q.isError)
                .forEach((q) => {
                  void q.refetch();
                })
            }
          >
            Reintentar
          </button>
        </div>
      )}

      <div className="resumen-columnas">
        <section className="resumen-panel resumen-agenda" aria-labelledby="resumen-agenda-titulo">
          <div className="resumen-panel-cabecera">
            <div>
              <h3 id="resumen-agenda-titulo">{esHoy ? 'La agenda de hoy' : 'Lo próximo en el viaje'}</h3>
              <p>{delDia ? fechaLarga(delDia.fecha) : 'Cada plan encuentra su lugar.'}</p>
            </div>
            {delDia && (
              <span className="resumen-etiqueta">
                {delDia.actividades.length} {delDia.actividades.length === 1 ? 'actividad' : 'actividades'}
              </span>
            )}
          </div>
          {it.isPending ? (
            <Esqueleto texto="Cargando la agenda" filas={3} />
          ) : it.isError ? (
            <div className="resumen-vacio">
              <Aviso error={it.error} />
            </div>
          ) : delDia ? (
            <ol className="resumen-actividades">
              {delDia.actividades.map((a) => (
                <li
                  key={a.id}
                  className={`resumen-actividad ${a.id === proxima?.id ? 'resumen-actividad-proxima' : ''}`}
                >
                  <div className="resumen-horario">
                    <time dateTime={`${a.fecha}T${a.horaInicio}`}>{a.horaInicio}</time>
                    <span>{horaFin(a.horaInicio, a.duracionMin)}</span>
                  </div>
                  <div className="resumen-actividad-datos">
                    <div className="resumen-actividad-titulo">
                      <h4>{a.titulo}</h4>
                      {a.id === proxima?.id && <span className="resumen-proxima">Próxima</span>}
                    </div>
                    {a.ubicacion && (
                      <a className="resumen-lugar" href={`https://www.openstreetmap.org/directions?to=${a.ubicacion.latitud},${a.ubicacion.longitud}`} target="_blank" rel="noreferrer">
                        {a.ubicacion.nombre} · Cómo llegar <Flecha />
                      </a>
                    )}
                    <p className="resumen-actividad-meta">
                      {duracion(a.duracionMin)}
                      {a.participantes.length > 0
                        ? ` · ${a.participantes.length} ${a.participantes.length === 1 ? 'participante' : 'participantes'}`
                        : ''}
                    </p>
                    {a.superposiciones.length > 0 && (
                      <p className="resumen-advertencia">Se superpone con otra actividad. Revisá los horarios.</p>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <div className="resumen-vacio">
              <p className="resumen-vacio-titulo">
                {dias.length ? 'No quedan actividades próximas' : 'El próximo plan empieza acá'}
              </p>
              <p>
                {dias.length
                  ? 'Podés revisar lo que hicieron o sumar nuevos planes al itinerario.'
                  : 'Reúnan las ideas del grupo y organicen las actividades del viaje.'}
              </p>
              <Link className="resumen-enlace" href={`${base}/itinerario`}>
                {esOrg ? 'Organizar el itinerario' : 'Explorar el itinerario'} <Flecha />
              </Link>
            </div>
          )}
          <div className="resumen-panel-pie">
            <Link className="resumen-enlace" href={`${base}/itinerario`}>
              Ver todos los días <Flecha />
            </Link>
          </div>
        </section>

        <div className="resumen-lateral">
          <section className="resumen-panel" aria-labelledby="resumen-pendientes-titulo">
            <div className="resumen-panel-cabecera">
              <div>
                <h3 id="resumen-pendientes-titulo">Tu participación</h3>
                <p>Lo que necesita un momento de vos.</p>
              </div>
            </div>
            <div className="resumen-pendiente-seccion">
              <div className="resumen-subtitulo">
                <h4>Para votar</h4>
                {!encuestas.isPending && !encuestas.isError && <span>{sinVotar.length}</span>}
              </div>
              {encuestas.isPending ? (
                <Esqueleto texto="Cargando votaciones" filas={1} />
              ) : encuestas.isError ? (
                <Aviso error={encuestas.error} />
              ) : sinVotar.length ? (
                <ul className="resumen-pendientes">
                  {sinVotar.slice(0, 3).map((e) => (
                    <li key={e.id}>
                      <Link href={`${base}/decidir`}>
                        <span>{e.pregunta}</span>
                        <small>
                          {e.opciones.length} opciones <Flecha />
                        </small>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="resumen-tranquilo">Estás al día con las votaciones.</p>
              )}
              <Link className="resumen-enlace" href={`${base}/decidir`}>
                {sinVotar.length > 3 ? `Ver las ${sinVotar.length} votaciones pendientes` : 'Decisiones'}{' '}
                <Flecha />
              </Link>
            </div>
            <div className="resumen-pendiente-seccion">
              <div className="resumen-subtitulo">
                <h4>Tus tareas</h4>
                {!tareas.isPending && !tareas.isError && <span>{misTareas.length}</span>}
              </div>
              {tareas.isPending ? (
                <Esqueleto texto="Cargando tus tareas" filas={1} />
              ) : tareas.isError ? (
                <Aviso error={tareas.error} />
              ) : misTareas.length ? (
                <ul className="resumen-pendientes">
                  {misTareas.slice(0, 3).map((t) => (
                    <li key={t.id}>
                      <Link href={`${base}/tareas`}>
                        <span>{t.titulo}</span>
                        <small className={t.vencida ? 'resumen-advertencia' : ''}>
                          {t.fechaLimite
                            ? `${t.vencida ? 'Vencida · ' : 'Hasta el '}${fechaLarga(t.fechaLimite)}`
                            : 'Sin fecha límite'}{' '}
                          <Flecha />
                        </small>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="resumen-tranquilo">No tenés tareas abiertas asignadas.</p>
              )}
              <Link className="resumen-enlace" href={`${base}/tareas`}>
                {misTareas.length > 3 ? `Ver tus ${misTareas.length} tareas` : 'Ver tareas del grupo'} <Flecha />
              </Link>
            </div>
          </section>
          <section className="resumen-panel resumen-balance" aria-labelledby="resumen-balance-titulo">
            <div className="resumen-panel-cabecera">
              <div>
                <h3 id="resumen-balance-titulo">Balance</h3>
                <p>Tu balance con el grupo.</p>
              </div>
            </div>
            <div className="resumen-balance-contenido">
              {saldos.isPending ? (
                <Esqueleto texto="Cargando tu balance" filas={1} />
              ) : saldos.isError ? (
                <Aviso error={saldos.error} />
              ) : miSaldo === undefined ? (
                <p className="resumen-tranquilo">Todavía no hay un saldo disponible para tu miembro.</p>
              ) : (
                <>
                  <p className="resumen-balance-etiqueta">
                    {miSaldo > 0 ? 'El grupo te debe' : miSaldo < 0 ? 'Le debés al grupo' : 'Estás al día'}
                  </p>
                  <p className={`resumen-balance-monto ${miSaldo < 0 ? 'resumen-balance-deuda' : ''}`}>
                    {dinero(Math.abs(miSaldo), viaje.monedaBase)}
                  </p>
                  <p className="resumen-tranquilo">
                    Gastos del grupo: {dinero(saldos.data?.totalGastado ?? 0, viaje.monedaBase)}
                  </p>
                </>
              )}
              <Link className="resumen-enlace" href={`${base}/gastos`}>
                Ver gastos y saldos <Flecha />
              </Link>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

function Dato({ titulo, valor, detalle }: { titulo: string; valor: ReactNode; detalle: string }) {
  return (
    <div className="resumen-dato">
      <dt>{titulo}</dt>
      <dd>{valor}</dd>
      <dd className="resumen-dato-detalle">{detalle}</dd>
    </div>
  );
}

function Flecha() {
  return <span aria-hidden="true">→</span>;
}

function Esqueleto({ texto, filas }: { texto: string; filas: number }) {
  return (
    <div className="resumen-cargando" role="status">
      <span className="resumen-solo-lector">{texto}</span>
      {Array.from({ length: filas }, (_, i) => (
        <div key={i} className="resumen-esqueleto" aria-hidden="true">
          <span />
          <span />
        </div>
      ))}
    </div>
  );
}
