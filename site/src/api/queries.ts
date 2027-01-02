import { QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post, Refusal } from './client'
import type { components } from './schema'

type Schemas = components['schemas']
export type Team = Schemas['Team']
export type Project = Schemas['Project']
export type Role = Schemas['Role']
export type RolePage = Schemas['RolePage']
export type Passed = Schemas['Passed']
export type Session = Schemas['Session']
export type Listed = Schemas['Listed']
export type Step = Schemas['Step']
export type Question = Schemas['Question']
export type State = Role['state']

export const queries = new QueryClient({
  defaultOptions: { queries: { retry: (count, error) => !(error instanceof Refusal) && count < 3 } },
})

/** Une ouverture sans suite se périme sans que rien ne change dans yah : la page la relit d'elle-même tant qu'elle est en cours. */
const whileOpening = (roles: Role[]) => (roles.some(one => one.opening?.state === 'asked' || one.opening?.state === 'starting') ? 30_000 : false)

export const useTeam = () => useQuery({ queryKey: ['team'], queryFn: () => get<Team>('/api/team'),
  refetchInterval: ({ state: { data } }) => (data ? whileOpening([...data.projects.flatMap(one => one.roles), ...data.strays]) : false) })

/** Les groupes d'autres personnes où elle est entrée ; l'adresse est celle du service en ligne (yah/groups_page.py), hors du schéma d'un espace. */
export type EnteredTask = { id: number; title: string; due: string | null; isUrgent: boolean }
/** `linked` : les noms des personnes à qui elle est liée. */
export type Entered = { isOpen: boolean; linked: string[]; entered: { group: string; color?: string | null; owner: string; href: string; tasks: EnteredTask[] }[] }
export const useEntered = (hasAccount: boolean) => useQuery({ queryKey: ['entered'], queryFn: () => get<Entered>('/api/groupes'), enabled: hasAccount,
  // Liée et dans aucun groupe, elle attend le geste d'une autre personne : la page le voit arriver.
  refetchInterval: ({ state: { data } }) => (awaitedOf(data).length ? 30_000 : false) })

/** Les personnes qui peuvent encore la faire entrer dans un premier groupe ; aucune dès qu'elle est dans un groupe. */
export const awaitedOf = (found: Entered | undefined) => (found && !found.entered.length ? found.linked : [])

export const usePreferences = () => useQuery({ queryKey: ['preferences'], queryFn: () => get<Schemas['Rules']>('/api/preferences') })

export const useRole = (name: string) => useQuery({
  queryKey: ['role', name], queryFn: () => get<RolePage>(`/api/roles/${encodeURIComponent(name)}`),
  refetchInterval: ({ state: { data } }) => (data ? whileOpening([data.role]) : false),
})

function useGesture<T>(gesture: (given: T) => Promise<Schemas['Written']>) {
  const client = useQueryClient()
  return useMutation({ mutationFn: gesture, onSettled: () => client.invalidateQueries() })
}

export const useWrite = (role: string) => useGesture((text: string) => post(`/api/roles/${encodeURIComponent(role)}/messages`, { text }))

/** Demander à sa machine d'ouvrir cet agent. */
export const useOpen = () => useGesture((role: string) => post(`/api/roles/${encodeURIComponent(role)}/open`))

export const useAnswer = () => useGesture(({ id, ...answer }: { id: number; upTo: number; choice?: number; text?: string }) =>
  post(`/api/demands/${id}/answer`, answer))

/** Relancer l'agent arrêté sur cette tâche. */
export const useResume = () => useGesture((id: number) => post(`/api/demands/${id}/resume`, {}))

/** « C'est fait », et son retour en arrière. */
export const useFinish = () => useGesture(({ id, upTo }: { id: number; upTo: number }) => post(`/api/demands/${id}/done`, { upTo }))
/** « Non, fais-le toi » : l'agent qui la lui confiait la porte seul. */
export const useHandOver = () => useGesture(({ id, upTo }: { id: number; upTo: number }) => post(`/api/tasks/${id}/hand-over`, { upTo }))
/** Vue, et rien à faire avant ce jour ; sans jour, elle revient maintenant. */
export const usePutOff = () => useGesture(({ id, upTo, until }: { id: number; upTo: number; until: string | null }) => post(`/api/tasks/${id}/put-off`, { upTo, until }))
/** « Plus la peine » : la tâche s'arrête sans réponse. */
export const useClose = () => useGesture(({ id, upTo }: { id: number; upTo: number }) => post(`/api/tasks/${id}/close`, { upTo }))
export const useUndo = () => useGesture((id: number) => post(`/api/demands/${id}/undo`, {}))

/** Les messages déjà lus, seulement si on les demande. */
export const useEarlierNews = (isWanted: boolean) => useQuery({ queryKey: ['news', 'earlier'], queryFn: () => get<Schemas['ToRead'][]>('/api/news/earlier'), enabled: isWanted })

export const useReadNews = () => useGesture((upTo: number) => post('/api/news/read', { upTo }))
