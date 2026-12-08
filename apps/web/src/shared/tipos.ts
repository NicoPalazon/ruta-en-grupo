/**
 * Tipos de las respuestas de la API.
 *
 * Todos los tipos de respuesta salen del OpenAPI de FastAPI (`Esquemas`, generado con `pnpm api:generar`):
 * si el backend cambia un `response_model`, TypeScript marca acá y en cada uso. Solo `UbicacionDto`
 * queda escrito a mano: es la forma de entrada de los formularios (id opcional).
 */
import type { Esquemas } from './api';

export type Rol = Esquemas['MiembroSalida']['rol'];
export type Usuario = Esquemas['UsuarioSalida'];
export type ViajeResumen = Esquemas['ViajeResumenSalida'];
export type Miembro = Esquemas['MiembroSalida'];
export type ViajeDetalle = Esquemas['ViajeDetalleSalida'];

/** Lugar como entrada de formularios (id opcional). La salida de la API es `Esquemas['UbicacionSalida']`. */
export interface UbicacionDto {
  id?: string;
  nombre: string;
  direccion: string | null;
  latitud: number;
  longitud: number;
}

export type Propuesta = Esquemas['PropuestaSalida'];
export type TipoPropuesta = Propuesta['tipo'];
export type EstadoPropuesta = Propuesta['estado'];
export type Encuesta = Esquemas['EncuestaSalida'];
export type Decision = Esquemas['DecisionSalida'];
export type Comentario = Esquemas['ComentarioSalida'];

export type Actividad = Esquemas['ActividadSalida'];
export type ActividadPendiente = Esquemas['ActividadPendienteSalida'];
export type Itinerario = Esquemas['ItinerarioSalida'];
export type Advertencia = Esquemas['AdvertenciaSalida'];

export type Gasto = Esquemas['GastoSalida'];

export type PaginaGastos = Esquemas['PaginaGastosSalida'];

export type Saldos = Esquemas['SaldosSalida'];

export type Tarea = Esquemas['TareaSalida'];

export type Reserva = Esquemas['ReservaSalida'];

export type PuntoEncuentro = Esquemas['PuntoEncuentroSalida'];

export type FeatureMapa = Esquemas['LugarEnMapa'];

export type MapaViaje = Esquemas['MapaSalida'];
