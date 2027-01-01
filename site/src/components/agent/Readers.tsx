import { useIsHome, useMembers } from '@/api/members'
import { useTeam } from '@/api/queries'

/** Qui d'autre lira un agent rangé dans ce groupe, dit avant le geste. La liste ne vaut que pour la première organisation : ailleurs, rien. */
export function Readers({ group }: { group: string }) {
  const isHome = useIsHome(), { data: found, error } = useMembers(!!useTeam().data?.hasAccount && isHome)
  if (!isHome) return null
  if (error) return <p role="status" className="text-sm text-fail">Je ne sais pas qui d'autre le lira : la liste des personnes n'a pas pu être lue.</p>
  const names = found?.members.filter(one => one.groups.some(it => it.group === group)).map(one => one.name) ?? []
  if (!names.length) return null
  return <p role="status" className="text-sm"><b>Dans « {group} », {names.join(', ')} {names.length > 1 ? 'liront' : 'lira'} ce qu'il écrit.</b></p>
}
