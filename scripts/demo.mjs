#!/usr/bin/env node
/**
 * Carga un viaje de demostración usando SOLO la API pública (como lo haría el front).
 * Uso: API_URL=http://localhost:8000 node scripts/demo.mjs (contra FastAPI)
 * Usuarios: ana@demo.com, beto@demo.com, caro@demo.com, dani@demo.com — contraseña: demo1234
 */
const BASE = (process.env.API_URL ?? 'http://localhost:8000') + '/api/v1';

// La sesión viaja en la cookie httpOnly `sesion` (ADR 0017). Node no guarda cookies solo:
// se toma del Set-Cookie del login y se reenvía en cada pedido, como haría el navegador.
async function pedir(token, metodo, ruta, body) {
  const r = await fetch(BASE + ruta, {
    method: metodo,
    headers: { 'content-type': 'application/json', ...(token ? { cookie: token } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const t = await r.text();
  if (!r.ok) throw new Error(`${metodo} ${ruta} → ${r.status} ${t}`);
  return { r, d: t ? JSON.parse(t) : null };
}

async function llamar(token, metodo, ruta, body) {
  return (await pedir(token, metodo, ruta, body)).d;
}

async function usuario(nombre, email) {
  let res;
  try {
    res = await pedir(null, 'POST', '/auth/registro', { nombre, email, password: 'demo1234' });
  } catch {
    res = await pedir(null, 'POST', '/auth/login', { email, password: 'demo1234' });
  }
  const cookie = res.r.headers.getSetCookie().find((c) => /^(?:__Host-)?sesion=/.test(c));
  if (!cookie) throw new Error('La API no entregó la cookie de sesión');
  return { ...res.d, token: cookie.split(';')[0] };
}

const hoy = new Date();
const iso = (d) => d.toISOString().slice(0, 10);
const masDias = (n) => iso(new Date(hoy.getTime() + n * 86_400_000));

const sesiones = [];

async function cargar() {
  const ana = await usuario('Ana Ríos', 'ana@demo.com');
  sesiones.push(ana.token);
  const A = (m, r, b) => llamar(ana.token, m, r, b);

  // Idempotente (REP-04): si Ana ya tiene el viaje de demo, no se crea otro.
  const existente = (await A('GET', '/viajes')).find((x) => x.nombre === 'Bariloche en verano');
  if (existente) {
    console.log(`Viaje de demo ya cargado: ${existente.id}`);
    console.log('Ingresá con ana@demo.com / demo1234 (organizadora) o beto@demo.com / demo1234.');
    return;
  }
  const beto = await usuario('Beto Paz', 'beto@demo.com');
  sesiones.push(beto.token);
  const caro = await usuario('Caro Méndez', 'caro@demo.com');
  sesiones.push(caro.token);
  const dani = await usuario('Dani Ferro', 'dani@demo.com');
  sesiones.push(dani.token);

  // El orden de las opciones de una encuesta no está garantizado (ids UUID v7 del mismo milisegundo):
  // se elige cada opción por su propuesta o por su efecto, nunca por su posición.
  const opcionDe = (encuesta, propuestaId) => encuesta.opciones.find((o) => o.propuestaId === propuestaId).id;
  const opcionSi = (encuesta) => encuesta.opciones.find((o) => o.efecto === 'APROBAR').id;

  const viaje = await A('POST', '/viajes', {
    nombre: 'Bariloche en verano',
    descripcion: 'Una semana de cerros, lagos y cerveza artesanal.',
    fechaInicio: masDias(-1),
    fechaFin: masDias(5),
    monedaBase: 'ARS',
  });
  const v = viaje.id;
  // El grupo se suma con el enlace general del viaje: no requiere email verificado (API-06),
  // a diferencia de una invitación individual por email.
  const enlace = await A('POST', `/viajes/${v}/enlace-invitacion`);
  for (const u of [beto, caro, dani]) {
    await llamar(u.token, 'POST', `/invitaciones/${enlace.token}/aceptar`);
  }
  const det = await A('GET', `/viajes/${v}`);
  const id = (u) => det.miembros.find((m) => m.usuarioId === u.usuario.id).id;

  // Propuestas y votación (CU1)
  const cabana = await llamar(beto.token, 'POST', `/viajes/${v}/propuestas`, {
    tipo: 'ALOJAMIENTO', titulo: 'Cabaña en Villa Los Coihues', costoEstimado: 480_000_00,
    enlaceReferencia: 'https://example.com/cabana', ubicacion: { nombre: 'Villa Los Coihues', latitud: -41.1675, longitud: -71.4012 },
    datos: { capacidad: 6, cantidadNoches: 6 },
  });
  const hostel = await llamar(caro.token, 'POST', `/viajes/${v}/propuestas`, {
    tipo: 'ALOJAMIENTO', titulo: 'Hostel en el centro', costoEstimado: 300_000_00,
    ubicacion: { nombre: 'Centro Cívico', latitud: -41.1335, longitud: -71.3103 }, datos: { cantidadNoches: 6 },
  });
  const enc = await A('POST', `/viajes/${v}/encuestas`, { pregunta: '¿Dónde dormimos?', propuestaIds: [cabana.id, hostel.id] });
  await llamar(beto.token, 'PUT', `/viajes/${v}/encuestas/${enc.id}/voto`, { opcionId: opcionDe(enc, cabana.id) });
  await llamar(dani.token, 'PUT', `/viajes/${v}/encuestas/${enc.id}/voto`, { opcionId: opcionDe(enc, cabana.id) });
  await llamar(caro.token, 'PUT', `/viajes/${v}/encuestas/${enc.id}/voto`, { opcionId: opcionDe(enc, hostel.id) });
  await A('POST', `/viajes/${v}/encuestas/${enc.id}/cerrar`);
  await A('POST', `/viajes/${v}/decisiones`, { propuestaId: cabana.id, encuestaId: enc.id });

  const catedral = await llamar(dani.token, 'POST', `/viajes/${v}/propuestas`, {
    tipo: 'ACTIVIDAD', titulo: 'Subir al Cerro Catedral', costoEstimado: 45_000_00,
    ubicacion: { nombre: 'Cerro Catedral', latitud: -41.1691, longitud: -71.4387 }, datos: { categoria: 'PASEO', duracionEstimadaMin: 240 },
  });
  const votacionCatedral = await A('POST', `/viajes/${v}/encuestas`, { pregunta: '¿Subimos al Cerro Catedral?', propuestaIds: [catedral.id] });
  await A('PUT', `/viajes/${v}/encuestas/${votacionCatedral.id}/voto`, { opcionIds: [opcionSi(votacionCatedral)] });
  const resultadoCatedral = await A('POST', `/viajes/${v}/encuestas/${votacionCatedral.id}/cerrar`);
  const pendienteCatedral = (await A('GET', `/viajes/${v}/itinerario`)).pendientes.find((a) => a.decisionId === resultadoCatedral.decisionId);
  const kayak = await llamar(caro.token, 'POST', `/viajes/${v}/propuestas`, {
    tipo: 'ACTIVIDAD', titulo: 'Kayak en el lago Gutiérrez', ubicacion: { nombre: 'Lago Gutiérrez', latitud: -41.1830, longitud: -71.4120 }, datos: { categoria: 'ACTIVIDAD' },
  });
  const cerveza = await llamar(beto.token, 'POST', `/viajes/${v}/propuestas`, {
    tipo: 'ACTIVIDAD', titulo: 'Cervecería Patagonia', ubicacion: { nombre: 'Km 24,7 Circuito Chico', latitud: -41.0640, longitud: -71.5245 }, datos: { categoria: 'RESTAURANTE' },
  });
  const enc2 = await A('POST', `/viajes/${v}/encuestas`, { pregunta: '¿Qué hacemos el jueves a la tarde?', propuestaIds: [kayak.id, cerveza.id], fechaCierre: new Date(hoy.getTime() + 2 * 86_400_000).toISOString() });
  await llamar(beto.token, 'PUT', `/viajes/${v}/encuestas/${enc2.id}/voto`, { opcionId: opcionDe(enc2, cerveza.id) });
  await llamar(caro.token, 'PUT', `/viajes/${v}/encuestas/${enc2.id}/voto`, { opcionId: opcionDe(enc2, kayak.id) });
  await llamar(caro.token, 'POST', `/viajes/${v}/comentarios`, { objetivoTipo: 'PROPUESTA', objetivoId: kayak.id, texto: 'Alquilan dobles a 20 mil la hora.' });

  // Itinerario (CU4)
  const hoyStr = iso(hoy);
  const actividadCatedral = await A('PUT', `/viajes/${v}/itinerario/actividades/${pendienteCatedral.id}/horario`, { fecha: hoyStr, horaInicio: '09:30', duracionMin: 240 });
  await A('POST', `/viajes/${v}/itinerario/actividades`, { fecha: hoyStr, titulo: 'Almuerzo en el refugio Lynch', horaInicio: '14:00', duracionMin: 90, ubicacion: { nombre: 'Refugio Lynch', latitud: -41.1590, longitud: -71.4470 } });
  await A('POST', `/viajes/${v}/itinerario/actividades`, { fecha: hoyStr, titulo: 'Atardecer en Playa Bonita', horaInicio: '20:00', duracionMin: 60, ubicacion: { nombre: 'Playa Bonita', latitud: -41.1095, longitud: -71.4080 } });
  await A('POST', `/viajes/${v}/itinerario/actividades`, { fecha: masDias(1), titulo: 'Circuito Chico en bici', horaInicio: '10:00', duracionMin: 300, ubicacion: { nombre: 'Km 18 Av. Bustillo', latitud: -41.0820, longitud: -71.4700 } });
  await A('POST', `/viajes/${v}/puntos-encuentro`, { actividadId: actividadCatedral.actividad.id, nombre: 'Base del cerro, junto a la boletería', fechaHora: new Date(hoy.getTime() + 3600_000).toISOString(), ubicacion: { nombre: 'Base Cerro Catedral', latitud: -41.1660, longitud: -71.4330 } });

  // Reservas y tareas
  await A('POST', `/viajes/${v}/reservas`, { tipo: 'ALOJAMIENTO', proveedor: 'Cabañas Los Coihues', codigoReserva: 'LC-2219', fechaReserva: masDias(-20), importe: 480_000_00, moneda: 'ARS' }).then((r) => A('POST', `/viajes/${v}/reservas/${r.id}/confirmar`));
  await A('POST', `/viajes/${v}/tareas`, { titulo: 'Comprar los pases del cerro', fechaLimite: hoyStr, responsableId: id(beto) });
  await A('POST', `/viajes/${v}/tareas`, { titulo: 'Llevar el botiquín', responsableId: id(ana) });

  // Gastos (CU2): la cena del TP — 100 mil, pagan 2, se divide entre 4
  const todos = [ana, beto, caro, dani].map(id);
  await A('POST', `/viajes/${v}/gastos`, { concepto: 'Cena en El Boliche de Alberto', fecha: hoyStr, montoTotal: 100_000_00, moneda: 'ARS', categoria: 'COMIDA', aportes: [{ miembroId: id(ana), monto: 60_000_00 }, { miembroId: id(beto), monto: 40_000_00 }], participantes: todos });
  await llamar(caro.token, 'POST', `/viajes/${v}/gastos`, { concepto: 'Nafta ida', fecha: masDias(-1), montoTotal: 85_000_00, moneda: 'ARS', categoria: 'TRANSPORTE', aportes: [{ miembroId: id(caro), monto: 85_000_00 }], participantes: todos });
  await llamar(dani.token, 'POST', `/viajes/${v}/gastos`, { concepto: 'Supermercado', fecha: masDias(-1), montoTotal: 62_340_00, moneda: 'ARS', categoria: 'COMPRAS', aportes: [{ miembroId: id(dani), monto: 62_340_00 }], participantes: todos, criterio: { tipo: 'POR_PORCENTAJE', params: { [id(ana)]: 20, [id(beto)]: 40, [id(caro)]: 20, [id(dani)]: 20 } } });
  await A('POST', `/viajes/${v}/reservas`, { tipo: 'ENTRADA', proveedor: 'Catedral Alta Patagonia', fechaReserva: hoyStr, importe: 180_000_00, moneda: 'ARS' });

  console.log(`Viaje de demo listo: ${v}\nIngresá con ana@demo.com / demo1234 (organizadora) o beto@demo.com / demo1234.`);
}
try {
  await cargar();
} finally {
  await Promise.allSettled(sesiones.map((token) => llamar(token, 'POST', '/auth/salir')));
}
