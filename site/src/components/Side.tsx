import { Link, NavLink, useLocation } from 'react-router'
import { useTeam } from '@/api/queries'
import { cn } from '@/lib/cn'
import { at } from '@/lib/place'
import { tint } from '@/lib/tint'
import { Orgs } from './Orgs'

const PLACES = [['Pour moi', '/a-faire'], ['Agents', '/equipe'], ['Tâches', '/taches'], ['Groupes', '/groupe']] as const
const ROW = 'flex min-h-9 items-center gap-2 rounded-xl px-2.5 text-sm font-medium text-mute hover:text-ink aria-[current]:bg-card aria-[current]:font-bold aria-[current]:text-ink'

/** Le menu de côté d'un grand écran : les quatre lieux, les groupes, la recherche et le compte. */
export function Side({ current, count, name, hasAccount }: { current: string | null; count: number; name?: string; hasAccount: boolean }) {
  const groups = useTeam().data?.projects ?? [], path = useLocation().pathname
  return (
    <nav aria-label="Menu" className="hidden w-52 shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-line px-3 py-3.5 lg:flex">
      <a href={at('/a-faire')} className="px-2.5 pb-2 text-lg font-bold">yah</a>
      <div data-named className="pb-2 empty:hidden [&>select]:w-full [&>select]:max-w-none"><Orgs /></div>
      {PLACES.map(([said, href]) => (
        <a key={href} href={at(href)} aria-current={href === current ? 'page' : undefined} className={ROW}>
          {said}
          {href === '/a-faire' && count > 0 && <span className="ml-auto rounded-full bg-primary px-1.5 text-[11px] font-bold text-on-primary">{count}</span>}
        </a>
      ))}
      {groups.map(one => <NavLink data-named key={one.name} to={`/groupe/${encodeURIComponent(one.name)}`} end className={cn(ROW, 'pl-5')}><span className="truncate" style={tint(one.color)}>{one.title}</span></NavLink>)}
      <span className="min-h-3 flex-1" />
      <Link to="/recherche" aria-current={current !== null && path === '/recherche' ? 'page' : undefined} className={ROW}>Chercher</Link>
      {name && <a data-named href={at(hasAccount ? '/compte' : '/reglages')} aria-current={path === '/compte' || path === '/reglages' ? 'page' : undefined} className={ROW}><span className="truncate">{name}</span></a>}
    </nav>
  )
}
