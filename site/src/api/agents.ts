import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from './client'
import type { components } from './schema'

export type Agent = components['schemas']['Agent']
export type AgentCard = components['schemas']['Card']
export type Choices = components['schemas']['Choices']
export type Model = components['schemas']['Model']
const at = (name: string) => `/api/agents/${encodeURIComponent(name)}`

export const useAgent = (name: string) => useQuery({ queryKey: ['agent', name], queryFn: () => get<Agent>(at(name)) })
export const useOldCard = (name: string, version: number | null) => useQuery({ queryKey: ['agent', name, 'card', version], enabled: version !== null, queryFn: () => get<AgentCard>(`${at(name)}/card/${version}`) })
export const useChoices = () => useQuery({ queryKey: ['agent-choices'], queryFn: () => get<Choices>('/api/agents/choices') })
export const useModels = (isWanted: boolean) => useQuery({ queryKey: ['models'], enabled: isWanted, queryFn: () => get<Model[]>('/api/models') })

/** Un changement rend l'agent tel qu'il est après lui. Refusé, il se relit, et ce qui est tapé reste. */
export function useAgentAct(name: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ to, ...given }: { to: 'card' | 'place' | 'name' | 'long-name' | 'private' | 'team' | 'archive'; [field: string]: unknown }) => post<Agent>(`${at(name)}/${to}`, given),
    onSuccess: after => client.setQueryData(['agent', after.name], after),
    onSettled: () => client.invalidateQueries(),
  })
}

export function useNewAgent() {
  const client = useQueryClient()
  return useMutation({ mutationFn: (given: { name: string; group: string; team?: string; under?: string }) => post<Agent>('/api/agents', given), onSettled: () => client.invalidateQueries() })
}

/** Placer un autre agent sous `boss` : sa fiche se relit d'abord, pour renvoyer son groupe, sa seconde équipe et sa version telles qu'elles sont. */
export function usePlaceUnder(boss: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (name: string) => {
      const { group, team, helps, version } = await get<Agent>(at(name))
      return post<Agent>(`${at(name)}/place`, { group, team, helps, version, under: boss })
    },
    onSettled: () => client.invalidateQueries(),
  })
}
