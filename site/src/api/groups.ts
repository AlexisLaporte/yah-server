import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { WholeTask } from '@/lib/tasks'
import { get, post } from './client'
import type { components } from './schema'

export type Group = components['schemas']['Group']
const at = (name: string) => `/api/groups/${encodeURIComponent(name)}`

export const useGroup = (name: string) => useQuery({ queryKey: ['group', name], queryFn: () => get<Group>(at(name)) })

/** Un changement rend le groupe tel qu'il est après lui. Refusé, il se relit, et ce qui est tapé reste. */
export function useGroupAct(name: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ to, ...given }: { to: string; [field: string]: unknown }) => post<Group>(`${at(name)}/${to}`, given),
    onSuccess: after => client.setQueryData(['group', name], after),
    onSettled: () => client.invalidateQueries(),
  })
}

export function useNewGroup() {
  const client = useQueryClient()
  return useMutation({ mutationFn: (given: { name: string; folder?: string }) => post<Group>('/api/groups', given), onSettled: () => client.invalidateQueries() })
}

/** Une tâche neuve : à un agent, à une personne du groupe, ou aux deux. */
export function useNewTask() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (given: { subject: string; text?: string; role?: string; human?: string; group: string }) => post<WholeTask>('/api/tasks', given), onSettled: () => client.invalidateQueries(),
  })
}
