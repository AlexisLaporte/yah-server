import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Which, WholeTask } from '@/lib/tasks'
import { get, post } from './client'
import type { components } from './schema'

type Page = components['schemas']['TaskPage']
export type Wanted = { which: Which; group: string; q: string; more?: Record<string, string> }

/** La liste, par pages pour ce qui est fini. Changer de filtre garde l'ancienne liste à l'écran jusqu'à la nouvelle. */
export const useTasks = ({ which, group, q, more = {} }: Wanted) => useInfiniteQuery({
  queryKey: ['tasks', which, group, q, more], initialPageParam: null as string | null, getNextPageParam: (page: Page) => page.next, placeholderData: keepPreviousData,
  queryFn: ({ pageParam }) => get<Page>(`/api/tasks?${new URLSearchParams({ which, ...more, ...(group && { group }), ...(q && { q }), ...(pageParam && { after: pageParam }) })}`),
})

/** Les tâches ouvertes d'un agent qu'elle peut relancer : sa page les liste sans leurs gestes. */
export const useResumable = (role: string) => new Set(useQuery({ queryKey: ['tasks', 'role', role], queryFn: () => get<Page>(`/api/tasks?${new URLSearchParams({ which: 'open', role })}`) })
  .data?.tasks?.filter(one => one.can.includes('resume')).map(one => one.id))

export const useTask = (id: number) => useQuery({ queryKey: ['task', id], queryFn: () => get<WholeTask>(`/api/tasks/${id}`) })

/** Un geste rend la tâche telle qu'elle est après lui. Refusé, elle se relit : ce qui est arrivé entre-temps s'affiche, et ce qui est tapé reste. */
export function useGesture(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ to, ...given }: { to: string; [field: string]: unknown }) => post<WholeTask>(`/api/tasks/${id}/${to}`, given),
    onSuccess: after => client.setQueryData(['task', id], after),
    onSettled: () => client.invalidateQueries(),
  })
}
