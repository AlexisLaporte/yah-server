import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import { type Role, type Team, useTeam } from '@/api/queries'
import { Chip, FIELD, Panes } from '@/components/Panes'
import { CrewLine, useCrews } from '@/components/CrewLine'
import { Badge, stateText } from '@/components/State'
import { foldedOf } from '@/lib/crews'
import { everyRole, type Filter, initials, roleLink, sectionsOf, shownState, STATE_NAMES, talkLink } from '@/lib/roles'
import { hasGraph, hasSide } from '@/lib/place'
import { lasting } from '@/lib/time'
import { tint } from '@/lib/tint'
import { Around } from '@/pages/Overview'

const FILTERS: [Filter, string][] = [['all', 'Tous'], ['waiting', "T'attendent"], ['working', 'Au travail'], ['idle', 'Au repos'], ['closed', 'Fermés']]

/** Où mène la ligne d'un agent : sa conversation ; sans session, ses tâches. */
export const agentLink = (role: Role): string => (role.sessions.length ? talkLink(role.name) : roleLink(role.name))
/** Celui qui s'ouvre de lui-même : le premier qui attend, sinon le premier ouvert. */
export const firstAgent = (team: Team): Role | undefined =>
  everyRole(team).find(one => shownState(one) === 'waiting') ?? everyRole(team).find(one => shownState(one) !== 'closed') ?? everyRole(team)[0]

function Line({ role, depth, isCurrent }: { role: Role; depth: number; isCurrent: boolean }) {
  const state = shownState(role)
  return (
    <li>
      <Link to={agentLink(role)} aria-current={isCurrent ? 'true' : undefined} style={{ paddingLeft: `${1 + depth * 0.9}rem` }}
        className="flex min-h-14 items-center gap-3 border-b border-hair py-2 pr-4 hover:bg-card lg:aria-[current]:bg-card">
        <Badge state={state}>{initials(role.name)}</Badge>
        <span className="min-w-0 flex-1">
          <b className="block truncate">{role.name}</b>
          <span className="block truncate text-[13px] text-mute">
            <span className={stateText(state)}>{STATE_NAMES[state]}</span>
            {role.since !== null && ` · ${lasting(role.since)}`}
            {role.current && ` · ${role.current.subject}`}
          </span>
        </span>
      </Link>
    </li>
  )
}

function AgentList({ team, current }: { team: Team; current?: string }) {
  const [filter, setFilter] = useState<Filter>('all'), [query, setQuery] = useState('')
  const sections = sectionsOf(team.projects, team.strays, filter, query)
  const crews = useCrews(), everyone = everyRole(team), isTree = filter === 'all' && !query.trim()
  return (
    <div className="min-h-0 flex-1 overflow-y-auto pb-6">
      <div className="flex flex-col gap-2 border-b border-line px-4 pt-4 pb-3">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-2xl font-bold tracking-tight">Agents</h2>
          {hasGraph() && <Link to="/equipe?vue=graphe" className="hidden min-h-9 content-center text-sm font-semibold hover:underline lg:block">Graphe ›</Link>}
        </div>
        <div role="group" aria-label="Agents à montrer" className="flex flex-wrap gap-1.5">{FILTERS.map(([id, said]) => <Chip key={id} isOn={filter === id && !query} onClick={() => { setFilter(id); setQuery('') }}>{said}</Chip>)}</div>
        <input type="search" value={query} onChange={event => setQuery(event.target.value)} aria-label="Aller à un agent" placeholder="Aller à un agent" className={FIELD} />
      </div>
      {sections.map(one => {
        const { rows, closed } = isTree ? foldedOf(one, everyone, crews.choices, current) : { rows: one.lines.map(line => ({ line })), closed: one.closed }
        return (
          <section key={one.name} aria-label={one.title}>
            <h3 className="px-4 pt-4 pb-1 text-sm font-bold" style={tint(one.color)}>{one.title}</h3>
            <ul>{rows.map(row => 'crew' in row
              ? <CrewLine key={`equipe:${row.crew.chief}`} crew={row.crew} onToggle={crews.toggle} inset={1} className="pr-4" />
              : <Line key={row.line.role.name} role={row.line.role} depth={row.line.depth} isCurrent={row.line.role.name === current} />)}</ul>
            {closed.length > 0 && (
              <details open={closed.some(role => role.name === current) || undefined}>
                <summary className="flex min-h-11 cursor-pointer items-center px-4 text-[13px] text-mute">{closed.length} fermé{closed.length > 1 && 's'}</summary>
                <ul>{closed.map(role => <Line key={role.name} role={role} depth={0} isCurrent={role.name === current} />)}</ul>
              </details>
            )}
          </section>
        )
      })}
      {!sections.length && <p className="px-4 py-10 text-center text-mute">{query ? 'Aucun agent de ce nom.' : filter === 'all' ? 'Aucun agent ici.' : 'Aucun agent dans cet état.'}</p>}
      <div className="flex flex-col gap-7 px-4 pt-6"><Around team={team} /></div>
    </div>
  )
}

/** Avec le menu de côté, la liste des agents reste à gauche de celui qu'on lit ; sinon la page est rendue seule. */
export function AgentPanes({ current, children }: { current?: string; children: ReactNode }) {
  const team = useTeam().data
  if (!hasSide() || !team) return children
  return <Panes label="Agents" isOpen={!!current} list={<AgentList team={team} current={current} />}>{children}</Panes>
}
