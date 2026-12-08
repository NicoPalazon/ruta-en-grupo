'use client';

import { useQuery } from '@tanstack/react-query';
import { get, type Esquemas } from './api';

export type ElementoCatalogo = Esquemas['CatalogoSalida'];

export const useMonedas = () => useQuery({ queryKey: ['monedas'], queryFn: () => get<ElementoCatalogo[]>('/monedas') });
export const useCategoriasGasto = () => useQuery({ queryKey: ['categorias-gasto'], queryFn: () => get<ElementoCatalogo[]>('/categorias-gasto') });
export const useCriteriosDivision = () => useQuery({ queryKey: ['criterios-division'], queryFn: () => get<ElementoCatalogo[]>('/criterios-division') });
