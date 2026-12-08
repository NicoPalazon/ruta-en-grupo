'use client';

import { useQuery } from '@tanstack/react-query';
import { FormEvent, useMemo, useState } from 'react';
import { del, get, post, put } from '../../shared/api';
import { useCategoriasGasto, useCriteriosDivision } from '../../shared/catalogos';
import { aCentavos, dinero, fechaCorta, hoyEn } from '../../shared/formato';
import type { Gasto, Itinerario, PaginaGastos, Saldos } from '../../shared/tipos';
import { Aviso, Boton, Campo, Cargando, Hoja, Selector, useAccion, Vacio } from '../../shared/ui';
import { Comentarios } from '../decisiones/Decidir';
import { useViaje } from '../viajes/ViajeLayout';
import '../planificacion/organizacion.css';
import './gastos.css';

/** CU2: perspectiva personal primero; el historial se filtra y pagina en la API. */
export function Gastos() {
  const categorias = useCategoriasGasto();
  const { viajeId, viaje, yoId, esOrg } = useViaje();
  const [vista, setVista] = useState<'propios' | 'todos'>('propios');
  const [pagina, setPagina] = useState(0);
  const [filtros, setFiltros] = useState({
    texto: '',
    categoria: '',
    desde: '',
    hasta: '',
  });
  const [borrador, setBorrador] = useState(filtros);
  const itinerario = useQuery({ queryKey: ['itinerario', viajeId],
    queryFn: () => get<Itinerario>(`/viajes/${viajeId}/itinerario`) });
  const actividades = [...(itinerario.data?.dias.flatMap(d => d.actividades) ?? []), ...(itinerario.data?.pendientes ?? [])];
  const [registrando, setRegistrando] = useState(false);
  const limite = 25;
  const params = new URLSearchParams({
    vista,
    limite: String(limite),
    desplazamiento: String(pagina * limite),
  });
  for (const [clave, valor] of Object.entries(filtros)) if (valor) params.set(clave, valor);
  const saldos = useQuery({
    queryKey: ['saldos', viajeId],
    queryFn: () => get<Saldos>(`/viajes/${viajeId}/saldos`),
  });
  const gastos = useQuery({
    queryKey: ['gastos', viajeId, yoId, vista, filtros, pagina],
    queryFn: () => get<PaginaGastos>(`/viajes/${viajeId}/gastos/historial?${params}`),
  });
  const liquidar = useAccion(
    (d: Saldos['deudasSugeridas'][number]) =>
      post(`/viajes/${viajeId}/liquidaciones`, d, {
        'idempotency-key': `${d.deudorId}-${d.acreedorId}-${d.monto}-${crypto.randomUUID()}`,
      }),
    [
      ['saldos', viajeId],
    ],
  );
  const m = (c: number) => dinero(c, viaje.monedaBase);
  const simplificar = useAccion((habilitada: boolean) => put(`/viajes/${viajeId}/saldos/simplificacion`, { habilitada }), [['saldos', viajeId]]);
  const miSaldo = saldos.data?.saldos.find((s) => s.miembroId === yoId)?.saldo;
  const pendientes = saldos.data?.deudasSugeridas.filter((d) => d.deudorId === yoId || d.acreedorId === yoId) ?? [];
  const cambiarVista = (v: 'propios' | 'todos') => {
    setVista(v);
    setPagina(0);
  };
  const tieneFiltros = Object.values(filtros).some(Boolean);

  const transferencias = (deudas: Saldos['deudasSugeridas']) => (
    <ul className="finanzas-transferencias">
      {deudas.map((d) => (
        <li key={`${d.deudorId}-${d.acreedorId}`}>
          <span>
            {d.deudorId === yoId
              ? `Le pagás a ${d.acreedor}`
              : d.acreedorId === yoId
                ? `${d.deudor} te paga`
                : `${d.deudor} le paga a ${d.acreedor}`}
          </span>
          <strong className="monto">{m(d.monto)}</strong>
          {(esOrg || d.deudorId === yoId || d.acreedorId === yoId) && (
            <Boton
              variante="secundario"
              disabled={liquidar.isPending || saldos.isFetching}
              onClick={() =>
                confirm(`¿Registrar el pago realizado de ${d.deudor} a ${d.acreedor} por ${m(d.monto)}? Esto no envía dinero.`) &&
                liquidar.mutate(d)
              }
            >
              Registrar pago
            </Boton>
          )}
        </li>
      ))}
    </ul>
  );

  return (
    <div className="finanzas">
      <header className="finanzas-cabecera">
        <div>
          <h2 className="solo-lector">Gastos</h2>
        </div>
        <Boton onClick={() => setRegistrando(true)}>Registrar gasto</Boton>
      </header>
      <nav className="seccion-vistas" aria-label="Vistas de Gastos">
        <button aria-pressed={vista === 'propios'} onClick={() => cambiarVista('propios')}>
          Personal
        </button>
        <button aria-pressed={vista === 'todos'} onClick={() => cambiarVista('todos')}>
          Grupo
        </button>
      </nav>

      <section className="finanzas-balance" aria-labelledby="mi-saldo-titulo">
        <div>
          <h3 id="mi-saldo-titulo">Balance</h3>
          {saldos.isPending ? (
            <Cargando texto="Consultando tu saldo" />
          ) : saldos.isError ? (
            <>
              <Aviso error={saldos.error} />
              <Boton variante="secundario" onClick={() => saldos.refetch()}>
                Reintentar saldo
              </Boton>
            </>
          ) : miSaldo === undefined ? (
            <p>No pudimos identificar tu saldo.</p>
          ) : (
            <p className={`finanzas-saldo ${miSaldo > 0 ? 'a-favor' : miSaldo < 0 ? 'a-pagar' : ''}`}>
              {miSaldo === 0 ? 'Estás al día' : miSaldo > 0 ? `Te deben ${m(miSaldo)}` : `Debés ${m(-miSaldo)}`}
            </p>
          )}
          <p className="finanzas-nota">Incluye todos tus gastos y pagos registrados, aunque filtres el historial.</p>
        </div>
        {saldos.data && (
          <div className="finanzas-tu-cuenta">
            <h4>Transferencias</h4>
            {pendientes.length ? transferencias(pendientes) : <p>No tenés transferencias pendientes.</p>}
            <p className="finanzas-nota">Son sugerencias para saldar las cuentas. Pagá por fuera de la app y después registralo.</p>
          </div>
        )}
        <Aviso error={liquidar.error} />
        {liquidar.isSuccess && <p role="status">Pago registrado. Tu saldo se actualizó.</p>}
      </section>

      {vista === 'todos' && (
        <section className="finanzas-grupo" aria-labelledby="cuentas-grupo-titulo">
          <div className="titulo-con-accion">
            <h3 id="cuentas-grupo-titulo">Grupo</h3>
            {saldos.data && (
              <span>
                Total de gastos: <strong className="monto">{m(saldos.data.totalGastado)}</strong>
              </span>
            )}
          </div>
          {saldos.data && <div className="finanzas-simplificacion">
            <div><h4>Simplificación</h4><p className="tenue">{saldos.data.simplificacionHabilitada ? `Activada · ${saldos.data.deudasSugeridas.length} pagos para saldar el grupo, con cantidad mínima garantizada.` : 'Desactivada. El plan actual puede necesitar más pagos.'}</p></div>
            {esOrg && <Boton variante="secundario" disabled={simplificar.isPending || saldos.isFetching} aria-pressed={saldos.data.simplificacionHabilitada} onClick={() => simplificar.mutate(!saldos.data!.simplificacionHabilitada)}>{simplificar.isPending ? 'Actualizando…' : saldos.data.simplificacionHabilitada ? 'Desactivar simplificación' : 'Activar simplificación'}</Boton>}
            <small className="ayuda">Conserva cuánto debe o cobra cada persona. Los saldos llegan a cero al registrar los pagos realizados.</small>
            <Aviso error={simplificar.error} />
          </div>}
          <details>
            <summary>Saldos</summary>
            {saldos.data && (
              <>
                <ul className="finanzas-saldos-grupo">
                  {saldos.data.saldos.map((s) => (
                    <li key={s.miembroId}>
                      <span>{s.miembroId === yoId ? 'Vos' : s.nombre}</span>
                      <span className="monto">
                        {s.saldo > 0 ? `A favor ${m(s.saldo)}` : s.saldo < 0 ? `Debe ${m(-s.saldo)}` : 'Al día'}
                      </span>
                    </li>
                  ))}
                </ul>
                <h4>Transferencias</h4>
                {saldos.data.deudasSugeridas.length ? transferencias(saldos.data.deudasSugeridas) : <p>El grupo está al día.</p>}
              </>
            )}
          </details>

        </section>
      )}

      <section className="finanzas-historial" aria-labelledby="historial-gastos-titulo">
        <Aviso error={categorias.error} />
        <h3 id="historial-gastos-titulo">Historial</h3>
        <form
          className="finanzas-filtros"
          onSubmit={(e) => {
            e.preventDefault();
            setFiltros(borrador);
            setPagina(0);
          }}
        >
          <Campo
            etiqueta="Buscar por concepto"
            type="search"
            maxLength={200}
            placeholder="Por ejemplo, cena"
            value={borrador.texto}
            onChange={(e) => setBorrador({ ...borrador, texto: e.target.value })}
          />
          <Selector
            etiqueta="Categoría"
            value={borrador.categoria}
            onChange={(e) => setBorrador({ ...borrador, categoria: e.target.value })}
          >
            <option value="">Todas</option>
            {(categorias.data ?? []).map(({ codigo: k, nombre: v }) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </Selector>
          <Campo
            etiqueta="Desde"
            type="date"
            value={borrador.desde}
            onChange={(e) => setBorrador({ ...borrador, desde: e.target.value })}
          />
          <Campo
            etiqueta="Hasta"
            type="date"
            min={borrador.desde || undefined}
            value={borrador.hasta}
            onChange={(e) => setBorrador({ ...borrador, hasta: e.target.value })}
          />
          <Boton type="submit" variante="secundario">
            Aplicar filtros
          </Boton>
          {tieneFiltros && (
            <Boton
              type="button"
              variante="fantasma"
              onClick={() => {
                const vacios = {
                  texto: '',
                  categoria: '',
                  desde: '',
                  hasta: '',
                };
                setFiltros(vacios);
                setBorrador(vacios);
                setPagina(0);
              }}
            >
              Limpiar
            </Boton>
          )}
        </form>
        {gastos.isPending ? (
          <Cargando texto="Consultando gastos" />
        ) : gastos.isError ? (
          <>
            <Aviso error={gastos.error} />
            <Boton variante="secundario" onClick={() => gastos.refetch()}>
              Reintentar historial
            </Boton>
          </>
        ) : (
          gastos.data && (
            <>
              <p className="finanzas-resultados" role="status">
                {gastos.data.items.length === 0
                  ? 'Sin resultados'
                  : `${pagina * limite + 1}–${Math.min((pagina + 1) * limite, gastos.data.total)} de ${gastos.data.total} gastos`}
              </p>
              {gastos.data.items.length === 0 ? (
                <Vacio
                  titulo={
                    pagina > 0
                      ? 'No quedan gastos en esta página'
                      : tieneFiltros
                        ? 'No hay gastos con esos filtros'
                        : vista === 'propios'
                          ? 'Todavía no hay gastos en los que participes'
                          : 'Todavía no hay gastos'
                  }
                >
                  <p>
                    {tieneFiltros ? 'Probá otra búsqueda o limpiá los filtros.' : 'Registrá quién pagó y entre quiénes se divide el gasto.'}
                  </p>
                  {pagina > 0 && (
                    <Boton variante="secundario" onClick={() => setPagina(0)}>
                      Volver al comienzo
                    </Boton>
                  )}
                </Vacio>
              ) : (
                <ul className="lista finanzas-lista">
                  {gastos.data.items.map((g) => (
                    <FilaGasto key={g.id} g={g} actividad={actividades.find(a => a.id === g.actividadId)?.titulo} categoriaNombre={categorias.data?.find((c) => c.codigo === g.categoria)?.nombre ?? g.categoria} />
                  ))}
                </ul>
              )}
              {gastos.data.total > limite && (
                <nav className="finanzas-paginacion" aria-label="Páginas del historial de gastos">
                  <Boton variante="secundario" disabled={pagina === 0 || gastos.isFetching} onClick={() => setPagina((p) => p - 1)}>
                    Anterior
                  </Boton>
                  <span>
                    Página {pagina + 1} de {Math.ceil(gastos.data.total / limite)}
                  </span>
                  <Boton
                    variante="secundario"
                    disabled={(pagina + 1) * limite >= gastos.data.total || gastos.isFetching}
                    onClick={() => setPagina((p) => p + 1)}
                  >
                    Siguiente
                  </Boton>
                </nav>
              )}
            </>
          )
        )}
      </section>
      <Hoja abierta={registrando} alCerrar={() => setRegistrando(false)} titulo="Registrar gasto">
        <Aviso error={itinerario.error} />
        <FormGasto actividades={actividades}
          alTerminar={() => {
            setRegistrando(false);
            setPagina(0);
          }}
        />
      </Hoja>
    </div>
  );
}

function FilaGasto({ g, categoriaNombre, actividad }: { g: Gasto; categoriaNombre: string; actividad?: string }) {
  const { viajeId, viaje, nombre, yoId, esOrg } = useViaje();
  const [abierta, setAbierta] = useState(false);
  const borrar = useAccion(
    () => del(`/viajes/${viajeId}/gastos/${g.id}`),
    [
      ['gastos', viajeId],
      ['saldos', viajeId],
    ],
  );
  const m = (c: number) => dinero(c, viaje.monedaBase);
  const pagaron = g.aportes.map((a) => (a.miembroId === yoId ? 'vos' : nombre(a.miembroId))).join(' y ');
  const verbo = g.aportes.length > 1 ? 'pagaron' : g.aportes[0]?.miembroId === yoId ? 'pagaste' : 'pagó';
  const miParte = g.partes.find((p) => p.miembroId === yoId)?.monto;
  const miAporte = g.aportes.filter((a) => a.miembroId === yoId).reduce((total, a) => total + a.monto, 0);
  return (
    <li className="fila fila-neutro fila-expandible">
      <div className="fila-principal">
        <button className="fila-titulo enlace-fila" aria-expanded={abierta} onClick={() => setAbierta(!abierta)}>
          <span>{g.concepto}</span>
          <small>
            {fechaCorta(g.fecha)}, {verbo} {pagaron}
            {miAporte > 0 ? ` · aportaste ${m(miAporte)}` : ''}
          </small>
        </button>
        <span className="finanzas-importes">
          <strong className="monto">{miParte !== undefined ? `Tu parte ${m(miParte)}` : 'Sin parte asignada'}</strong>
          <small>Total {m(g.montoTotal)}</small>
        </span>
      </div>
      {abierta && (
        <div className="fila-detalle">
          <div className="dos-columnas">
            <div>
              <h4>Pagaron</h4>
              <ul className="mini">
                {g.aportes.map((a) => (
                  <li key={a.miembroId}>
                    {nombre(a.miembroId)} <span className="monto">{m(a.monto)}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h4>Le toca a</h4>
              <ul className="mini">
                {g.partes.map((p) => (
                  <li key={p.miembroId}>
                    {nombre(p.miembroId)} <span className="monto">{m(p.monto)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
          <p className="tenue">{categoriaNombre}</p>
          {g.actividadId && <p>Actividad: {actividad ?? g.actividadId}</p>}
          {(esOrg || g.registradoPorMiembroId === yoId) && (
            <Boton
              variante="peligro"
              onClick={() => confirm(`¿Eliminar "${g.concepto}"? Los saldos se recalculan.`) && borrar.mutate(undefined)}
            >
              Eliminar gasto
            </Boton>
          )}
          <Aviso error={borrar.error} />
          <Comentarios objetivoTipo="GASTO" objetivoId={g.id} />
        </div>
      )}
    </li>
  );
}

type Criterio = 'IGUALITARIA' | 'POR_PORCENTAJE' | 'POR_MONTO';

function FormGasto({ actividades, alTerminar }: { actividades: { id: string; titulo: string }[]; alTerminar: () => void }) {
  const categorias = useCategoriasGasto();
  const criterios = useCriteriosDivision();
  const { viajeId, viaje, miembros, yoId } = useViaje();
  const clave = useMemo(() => (crypto.randomUUID ? crypto.randomUUID() : String(Math.random())), []);
  const [actividadId, setActividadId] = useState('');
  const [concepto, setConcepto] = useState('');
  const [monto, setMonto] = useState('');
  const [fecha, setFecha] = useState(hoyEn(viaje.zonaHoraria));
  const [categoria, setCategoria] = useState('COMIDA');
  const [varios, setVarios] = useState(false);
  const [pagador, setPagador] = useState(yoId);
  const [aportes, setAportes] = useState<Record<string, string>>({});
  const [participantes, setParticipantes] = useState<string[]>(miembros.map((m) => m.id));
  const [criterio, setCriterio] = useState<Criterio>('IGUALITARIA');
  const [params, setParams] = useState<Record<string, string>>({});
  const [errorLocal, setErrorLocal] = useState<string | null>(null);
  const total = aCentavos(monto);

  const registrar = useAccion(
    (b: unknown) => post(`/viajes/${viajeId}/gastos`, b, { 'idempotency-key': clave }),
    [['gastos', viajeId], ['saldos', viajeId]],
    alTerminar,
  );

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    setErrorLocal(null);
    if (total == null || total <= 0) return setErrorLocal('Ingresá un monto mayor a 0.');
    if (participantes.length === 0) return setErrorLocal('Elegí al menos una persona que participó.');
    const listaAportes = varios
      ? Object.entries(aportes)
          .map(([miembroId, v]) => ({ miembroId, monto: aCentavos(v) ?? 0 }))
          .filter((a) => a.monto > 0)
      : [{ miembroId: pagador, monto: total }];
    const p: Record<string, number> = {};
    if (criterio !== 'IGUALITARIA') {
      for (const id of participantes) {
        const v = params[id] ?? '';
        p[id] = criterio === 'POR_MONTO' ? (aCentavos(v) ?? 0) : Number(v.replace(',', '.')) || 0;
      }
    }
    registrar.mutate({ actividadId: actividadId || null, concepto, fecha, montoTotal: total, moneda: viaje.monedaBase, categoria, aportes: listaAportes, participantes, criterio: { tipo: criterio, params: p } });
  };

  const sumaAportes = Object.values(aportes).reduce((a, v) => a + (aCentavos(v) ?? 0), 0);
  const m = (c: number) => dinero(c, viaje.monedaBase);

  return (
    <form className="pila" onSubmit={enviar}>
      <Campo etiqueta="Concepto" placeholder="Ej.: Cena en la cervecería" required value={concepto} onChange={(e) => setConcepto(e.target.value)} />
      <div className="tres-columnas">
        <Selector etiqueta="Actividad (opcional)" value={actividadId} onChange={e => setActividadId(e.target.value)}>
          <option value="">Sin actividad</option>
          {actividades.map(a => <option key={a.id} value={a.id}>{a.titulo}</option>)}
        </Selector>
        <Campo etiqueta={`Monto (${viaje.monedaBase})`} inputMode="decimal" required placeholder="0" value={monto} onChange={(e) => setMonto(e.target.value)} />
        <Campo etiqueta="Fecha" type="date" required value={fecha} onChange={(e) => setFecha(e.target.value)} />
        <Selector etiqueta="Categoría" value={categoria} onChange={(e) => setCategoria(e.target.value)}>
          {(categorias.data ?? []).map(({ codigo: k, nombre: v }) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Selector>
      </div>

      <fieldset className="grupo-campos">
        <legend>Quién pagó</legend>
        {!varios ? (
          <Selector etiqueta="Pagó" value={pagador} onChange={(e) => setPagador(e.target.value)}>
            {miembros.map((mb) => (
              <option key={mb.id} value={mb.id}>
                {mb.id === yoId ? 'Vos' : mb.nombre}
              </option>
            ))}
          </Selector>
        ) : (
          <div className="lista-montos">
            {miembros.map((mb) => (
              <Campo key={mb.id} etiqueta={mb.id === yoId ? 'Vos' : mb.nombre} inputMode="decimal" placeholder="0" value={aportes[mb.id] ?? ''} onChange={(e) => setAportes({ ...aportes, [mb.id]: e.target.value })} />
            ))}
            {total != null && sumaAportes !== total && <small className="ayuda">Falta repartir {m(total - sumaAportes)} entre quienes pagaron.</small>}
          </div>
        )}
        <label className="casilla">
          <input type="checkbox" checked={varios} onChange={(e) => setVarios(e.target.checked)} /> Pagaron varias personas
        </label>
      </fieldset>

      <fieldset className="grupo-campos">
        <legend>Entre quiénes se divide</legend>
        <div className="acciones"><Boton type="button" variante="secundario" onClick={() => setParticipantes(miembros.map((mb) => mb.id))}>Dividir entre todos</Boton><small className="ayuda">{participantes.length} de {miembros.length} integrantes</small></div>
        <div className="casillas">
          {miembros.map((mb) => (
            <label key={mb.id} className="casilla">
              <input
                type="checkbox"
                checked={participantes.includes(mb.id)}
                onChange={(e) => setParticipantes(e.target.checked ? [...participantes, mb.id] : participantes.filter((x) => x !== mb.id))}
              />
              {mb.id === yoId ? 'Vos' : mb.nombre}
            </label>
          ))}
        </div>
        <Selector etiqueta="Cómo se divide" value={criterio} onChange={(e) => setCriterio(e.target.value as Criterio)}>
          {criterios.data?.map((c) => <option key={c.codigo} value={c.codigo}>{c.nombre}</option>)}
        </Selector>
        {criterio === 'IGUALITARIA' && total != null && participantes.length > 0 && <small className="ayuda">A cada uno le tocan unos {m(Math.floor(total / participantes.length))}.</small>}
        {criterio !== 'IGUALITARIA' && (
          <div className="lista-montos">
            {participantes.map((id) => (
              <Campo
                key={id}
                etiqueta={`${miembros.find((x) => x.id === id)?.nombre ?? ''} ${criterio === 'POR_PORCENTAJE' ? '(%)' : `(${viaje.monedaBase})`}`}
                inputMode="decimal"
                value={params[id] ?? ''}
                onChange={(e) => setParams({ ...params, [id]: e.target.value })}
              />
            ))}
          </div>
        )}
      </fieldset>

      <Aviso error={errorLocal ?? registrar.error ?? categorias.error ?? criterios.error} />
      <Boton type="submit" disabled={registrar.isPending || categorias.isPending || criterios.isPending || categorias.isError || criterios.isError}>
        Registrar gasto
      </Boton>
    </form>
  );
}
