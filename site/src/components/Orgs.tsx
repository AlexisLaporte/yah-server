import { useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'
import { PLACE } from '@/lib/place'

type Org = { name: string; href: string; isHome: boolean; waiting: number | null }

/** Passer d'une de ses organisations à une autre ; rien quand elle n'en a qu'une. La page se recharge : tout ce qu'elle montre change. */
export function Orgs() {
  const { data: orgs } = useQuery({ queryKey: ['organisations'], queryFn: () => get<Org[]>('/api/organisations') })
  if (!Array.isArray(orgs) || orgs.length < 2) return null
  const here = orgs.find(one => (PLACE ? decodeURIComponent(one.href) === decodeURIComponent(PLACE) : one.isHome))
  return (
    <select aria-label="Organisation" value={here?.href ?? ''} className="h-9 max-w-32 min-w-0 rounded-full border border-line bg-desk px-2.5 text-base lg:max-w-48 lg:text-sm"
      onChange={event => { const next = orgs.find(one => one.href === event.target.value); if (next) location.assign(`${next.isHome ? '' : next.href}/a-faire`) }}>
      {orgs.map(one => <option key={one.href} value={one.href}>{one.name}{one.waiting ? ` · ${one.waiting}` : ''}</option>)}
    </select>
  )
}
