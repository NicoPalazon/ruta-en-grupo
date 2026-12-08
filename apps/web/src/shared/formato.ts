/** Formatos es-AR. Los montos viajan en centavos (enteros). */

export function dinero(centavos: number, moneda = 'ARS') {
  return new Intl.NumberFormat('es-AR', { style: 'currency', currency: moneda, minimumFractionDigits: centavos % 100 === 0 ? 0 : 2, maximumFractionDigits: 2 }).format(centavos / 100);
}

/** "1.500,50" | "1500.5" | "1500" → 150050 centavos. null si no es un número válido. */
export function aCentavos(texto: string): number | null {
  const limpio = texto.trim().replace(/\s/g, '');
  if (!limpio) return null;
  const normal = /,\d{1,2}$/.test(limpio) ? limpio.replace(/\./g, '').replace(',', '.') : limpio.replace(/,/g, '');
  const n = Number(normal);
  if (!Number.isFinite(n) || n < 0) return null;
  return Math.round(n * 100);
}

export function aPesos(centavos: number | null | undefined) {
  return centavos == null ? '' : String(centavos / 100).replace('.', ',');
}

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];

const fechaUTC = (iso: string) => new Date(`${iso}T12:00:00Z`);

export function fechaCorta(iso: string | null) {
  if (!iso) return '';
  const d = fechaUTC(iso);
  return `${d.getUTCDate()} ${MESES[d.getUTCMonth()]}`;
}

export function fechaLarga(iso: string) {
  const d = fechaUTC(iso);
  return `${DIAS[d.getUTCDay()]} ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]}`;
}

export function rangoFechas(desde: string | null, hasta: string | null) {
  if (!desde || !hasta) return 'Sin fechas todavía';
  const a = fechaUTC(desde);
  const b = fechaUTC(hasta);
  const dias = Math.round((b.getTime() - a.getTime()) / 86_400_000) + 1;
  return `${fechaCorta(desde)} al ${fechaCorta(hasta)} ${b.getUTCFullYear()}, ${dias} ${dias === 1 ? 'día' : 'días'}`;
}

export function horaFin(horaInicio: string, duracionMin: number) {
  const [h, m] = horaInicio.split(':').map(Number);
  const t = (h * 60 + m + duracionMin) % (24 * 60);
  return `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;
}

export function duracion(min: number) {
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const r = min % 60;
  return r ? `${h} h ${r} min` : `${h} h`;
}

/** Fecha de hoy en la zona horaria del viaje (YYYY-MM-DD). */
export function hoyEn(zona: string) {
  try {
    return new Intl.DateTimeFormat('en-CA', { timeZone: zona, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

export function haceCuanto(iso: string) {
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 10) return 'recién';
  if (s < 60) return `hace ${s} s`;
  const m = Math.round(s / 60);
  if (m < 60) return `hace ${m} min`;
  return `hace ${Math.round(m / 60)} h`;
}

export function iniciales(nombre: string) {
  return nombre
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join('');
}

export const ETIQUETA_TIPO: Record<string, string> = {
  DESTINO: 'Destino',
  ALOJAMIENTO: 'Alojamiento',
  ACTIVIDAD: 'Actividad',
  TRANSPORTE: 'Transporte',
  FECHAS: 'Fechas',
};
