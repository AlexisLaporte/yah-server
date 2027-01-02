import { useState } from 'react'
import type { Role, State, Team } from '@/api/queries'
import { cn } from '@/lib/cn'
import { tint } from '@/lib/tint'
import { everyRole, type Filter, type Section, sectionsOf, shownState } from '@/lib/roles'
import { CrewLine, useCrews } from './CrewLine'
import { RoleRow } from './RoleRow'
import { foldedOf } from '@/lib/crews'
import { Dot, stateText } from './State'
import { at } from '@/lib/place'

const FOLDED = 'yah.projets-replies'

/** Les projets repliés, retenus sur l'appareil. */
function useFolded() {
  const [names, setNames] = useState<string[]>(() => JSON.parse(localStorage.getItem(FOLDED) ?? '[]'))
  const toggle = (name: string) => {
    const next = names.includes(name) ? names.filter(one => one !== name) : [...names, name]
    localStorage.setItem(FOLDED, JSON.stringify(next))
    setNames(next)
  }
  return { names, toggle }
}

const SAID: [State, (count: number) => string][] = [
  ['waiting', count => count > 1 ? "t'attendent" : "t'attend"], ['working', () => 'au travail'], ['idle', () => 'au repos'],
]
const countOf = (roles: Role[], state: State) => roles.filter(one => shownState(one) === state).length

type Given = { section: Section; isOpen: boolean; onToggle: () => void; everyone: Role[] | null; crews: ReturnType<typeof useCrews> }

/** `everyone` : tous les rôles, donné sous l'organigramme seulement ; un filtre ou une recherche ne plie rien. */
function ProjectSection({ section, isOpen, onToggle, everyone, crews }: Given) {
  const { rows, closed } = everyone ? foldedOf(section, everyone, crews.choices) : { rows: section.lines.map(line => ({ line })), closed: section.closed }
  const { roles, title } = section, open = roles.filter(one => shownState(one) !== 'closed').length
  return (
    <section aria-label={title}>
      <div className="flex min-h-11 items-center justify-between gap-3 border-b border-line">
        <h2 className="flex min-w-0 items-center text-[17px] font-bold">
          <button type="button" aria-expanded={isOpen} aria-label={`Agents de ${title}`} onClick={onToggle} className="-ml-2 flex size-9 shrink-0 items-center justify-center text-sm">{isOpen ? '▾' : '▸'}</button>
          {section.href ? <a href={at(section.href)} style={tint(section.color)} className="truncate hover:underline">{title}</a> : title}
        </h2>
        <p className="flex shrink-0 gap-4 text-[13px] text-mute">
          {SAID.map(([state, said]) => {
            const count = countOf(roles, state)
            return count > 0 && <span key={state} className={cn(stateText(state), state === 'idle' && 'hidden font-normal lg:inline')}>{count} {said(count)}</span>
          })}
          <span className="hidden sm:inline">{roles.length ? `${open} ouvert${open > 1 ? 's' : ''} sur ${roles.length}` : 'aucun agent'}</span>
        </p>
      </div>
      {isOpen && (
        <>
          <ul>{rows.map(one => 'crew' in one ? <CrewLine key={`equipe:${one.crew.chief}`} crew={one.crew} onToggle={crews.toggle} className="lg:pr-1.5" /> : <RoleRow key={one.line.role.name} {...one.line} />)}</ul>
          {closed.length > 0 && (
            <details open={closed.some(one => one.opening) || undefined}>
              <summary className="flex min-h-11 cursor-pointer items-center gap-3 py-1.5 text-[13px] text-mute hover:text-ink lg:px-1.5">
                <span className="min-w-0 flex-1 wrap-anywhere">{closed.length} fermé{closed.length > 1 && 's'} : {closed.map(one => one.name).join(', ')}</span>
                <span className="shrink-0 font-semibold">montrer ›</span>
              </summary>
              <ul>{closed.map(one => <RoleRow key={one.name} role={one} />)}</ul>
            </details>
          )}
        </>
      )}
    </section>
  )
}

/** Toutes les équipes : chaque projet et son organigramme, avec l'état et la tâche de chacun. */
export function RoleList({ team }: { team: Team }) {
  const [filter, setFilter] = useState<Filter>('all')
  const [query, setQuery] = useState('')
  const folded = useFolded(), crews = useCrews(), roles = everyRole(team)
  const filters: [Filter, string][] = [
    ['all', 'Tout'], ['waiting', "T'attendent"], ['working', 'Au travail'], ['idle', 'Au repos'], ['closed', 'Fermés'],
  ]
  const isTree = filter === 'all' && !query.trim()
  const sections = sectionsOf(team.projects, team.strays, filter, query)
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
        <div role="group" aria-label="Agents à montrer" className="-mx-4 flex gap-1.5 overflow-x-auto px-4 [scrollbar-width:none] lg:mx-0 lg:px-0">
          {filters.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={filter === id && !query} onClick={() => { setFilter(id); setQuery('') }}
              className="min-h-11 rounded-full bg-card px-3.5 text-[13px] font-semibold whitespace-nowrap aria-pressed:bg-primary aria-pressed:text-on-primary lg:min-h-8">
              {id !== 'all' && <Dot state={id} className="mr-1.5" />}{label}{id !== 'all' && ` ${countOf(roles, id)}`}
            </button>
          ))}
        </div>
        <input type="search" value={query} onChange={event => setQuery(event.target.value)} aria-label="Aller à un agent" placeholder="Aller à un agent"
          className="h-11 rounded-full border border-line bg-desk px-4 text-base lg:h-9 lg:w-64 lg:text-sm" />
      </div>
      {sections.map(one => (
        <ProjectSection key={one.name} section={one} isOpen={!isTree || !folded.names.includes(one.name)} onToggle={() => folded.toggle(one.name)} everyone={isTree ? roles : null} crews={crews} />
      ))}
      {!sections.length && <p className="py-10 text-center text-mute">{query ? 'Aucun agent de ce nom.' : 'Aucun agent dans cet état.'}</p>}
    </div>
  )
}
