import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post, Refusal } from './client'
import { PLACE } from '@/lib/place'

/** `/api/membres` agit toujours sur sa première organisation : ailleurs, rien qui ouvre ou ferme à une personne ne se montre. Faux tant qu'on ne sait pas. */
export function useIsHome(): boolean {
  const { data } = useQuery({ queryKey: ['organisations'], enabled: !!PLACE, queryFn: () => get<{ href: string; isHome: boolean }[]>('/api/organisations') })
  return !PLACE || !!data?.some(one => one.isHome && decodeURIComponent(one.href) === decodeURIComponent(PLACE))
}

/** Les membres de son organisation. L'adresse est celle du service en ligne (yah/members_page.py), hors du schéma d'un espace. */
export type Member = { account: number; name: string; link: number; groups: { group: string; place: 'intervenant' | 'observateur'; since: string }[]; tasks: { id: number; title: string; since: string }[] }
export type Place = Member['groups'][number]['place']
export type Members = { members: Member[]; groups: string[]; places: string[]; roles: { active: number; private: number }; invited: { id: number; group: string; address: string; expiresAt: string }[]; canInvite?: boolean }

/** `null` : yah n'a pas allumé les places dans un groupe, ou ce compte n'a pas d'espace ; il n'y a alors rien à montrer. */
export const useMembers = (hasAccount: boolean) => useQuery({
  queryKey: ['members'], enabled: hasAccount,
  queryFn: () => get<Members>('/api/membres').catch((error: unknown) => {
    if (error instanceof Refusal && (error.status === 404 || error.status === 409)) return null
    throw error
  }),
})

/** Un geste sur les membres rend leur liste telle qu'elle est après lui. */
export function useMembersAct() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ to, ...given }: { to: 'place' | 'retirer' | 'ouvrir' | 'fermer' | 'annuler'; [field: string]: unknown }) => post<Members>(`/api/membres/${to}`, given),
    onSuccess: after => client.setQueryData(['members'], after),
    onSettled: () => client.invalidateQueries(),
  })
}

/** Inviter par e-mail : le lien est rendu cette seule fois. */
export function useInvite() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (given: { group: string; address: string }) => post<Members & { link: string; until: string }>('/api/membres/inviter', given),
    gcTime: 0,
    onSuccess: ({ link: _link, until: _until, ...after }) => client.setQueryData(['members'], after),
    onSettled: () => client.invalidateQueries(),
  })
}
