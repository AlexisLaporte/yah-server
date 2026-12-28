import { QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post, Refusal } from './client'
import type { components } from './schema'

type Schemas = components['schemas']
export type Team = Schemas['Team']
export type Project = Schemas['Project']
export type Role = Schemas['Role']
export type RolePage = Schemas['RolePage']
export type Session = Schemas['Session']
export type Listed = Schemas['Listed']
export type Step = Schemas['Step']
export type Question = Schemas['Question']
export type State = Role['state']

export const queries = new QueryClient({
  defaultOptions: { queries: { retry: (count, error) => !(error instanceof Refusal) && count < 3 } },
})

export const useTeam = () => useQuery({ queryKey: ['team'], queryFn: () => get<Team>('/api/team') })

export const usePreferences = () => useQuery({ queryKey: ['preferences'], queryFn: () => get<Schemas['Rules']>('/api/preferences') })

export const useRole = (name: string) => useQuery({
  queryKey: ['role', name], queryFn: () => get<RolePage>(`/api/roles/${encodeURIComponent(name)}`),
})

function useGesture<T>(gesture: (given: T) => Promise<Schemas['Written']>) {
  const client = useQueryClient()
  return useMutation({ mutationFn: gesture, onSettled: () => client.invalidateQueries() })
}

export const useWrite = (role: string) => useGesture((text: string) => post(`/api/roles/${encodeURIComponent(role)}/messages`, { text }))

export const useAnswer = () => useGesture(({ id, ...answer }: { id: number; upTo: number; choice?: number; text?: string }) =>
  post(`/api/demands/${id}/answer`, answer))
