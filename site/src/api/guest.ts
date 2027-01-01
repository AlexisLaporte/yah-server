import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from './client'

// Les deux adresses rendent un JSON sans modèle déclaré : leur forme est celle de yah/guest_api.py.
export type GuestTask = {
  id: number; version: number; title: string; hidden: 'personne' | 'prive' | 'ailleurs' | 'avant' | null; status: 'ouverte' | 'faite' | 'abandonnee'
  isLater: boolean; isUrgent: boolean; due: string | null; carrier: string; isAgent: boolean; partner: string | null; author: string | null
  isMine: boolean; isShared: boolean; isAsked: boolean; options: string[]; text: string | null; result: string | null
  messages: { id: number; author: string; text: string }[]; can: ('ecrire' | 'faite' | 'abandonnee')[]
}
export type GuestGroup = {
  account: number; owner: string; group: string; color: string | null; place: string; canWrite: boolean
  agents: { name: string; open: number }[]; brief: string | null; current: string | null; tasks: GuestTask[]
}
export type LoneTask = { account: number; owner: string; task: GuestTask }
export type Gesture = { id: number; gesture: 'ecrire' | 'faite' | 'abandonnee'; text?: string; version?: number }
export type Asking = { title: string; text?: string; to: string | null }

// Sans relecture à intervalle : chaque lecture marque le groupe comme vu, et un onglet oublié supprimerait l'e-mail qui la prévient.
export const useGuestGroup = (account: number, group: string) => useQuery({ queryKey: ['guest', account, group],
  queryFn: () => get<GuestGroup>(`/api/chez/groupe?account=${account}&group=${encodeURIComponent(group)}`) })
export const useLoneTask = (account: number, id: number) => useQuery({ queryKey: ['guest', account, id],
  queryFn: () => get<LoneTask>(`/api/chez/tache?account=${account}&id=${id}`) })

/** Un geste rend la page telle qu'elle est après lui. `group` nul : la tâche ouverte seule. */
export function useGuestGesture(account: number, group: string | null) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (given: Gesture) => post<GuestGroup | LoneTask>('/api/chez/geste', { account, group, ...given }),
    onSuccess: (after, given) => client.setQueryData(['guest', account, group ?? given.id], after),
    onError: () => client.invalidateQueries({ queryKey: ['guest', account] }),
  })
}

export function useGuestAsk(account: number, group: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (given: Asking) => post<GuestGroup>('/api/chez/demander', { account, group, ...given }),
    onSuccess: after => client.setQueryData(['guest', account, group], after),
  })
}
