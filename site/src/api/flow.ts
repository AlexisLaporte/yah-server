import { useQuery } from '@tanstack/react-query'
import type { Flow } from '@/lib/flow'
import { get } from './client'

/** Le volume de tâches et de messages d'une période : des nombres et des noms. Relu chaque minute, pas à chaque changement en direct. */
export const useFlow = (days: number) => useQuery({ queryKey: ['flow', days], queryFn: () => get<Flow>(`/api/flow?days=${days}`), refetchInterval: 60_000 })
