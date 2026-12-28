import { useState } from 'react'
import { Link } from 'react-router'
import type { Role, State, Team } from '@/api/queries'
import { cn } from '@/lib/cn'
import { everyRole, type Filter, roleLink, type Section, sectionsOf, stateOf } from '@/lib/roles'
import { RoleRow } from './RoleRow'
import { Dot, stateText } from './State'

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
const countOf = (roles: Role[], state: State) => roles.filter(one => stateOf(one) === state).length

function ProjectSection({ section, isOpen, onToggle }: { section: Section; isOpen: boolean; onToggle: () => void }) {
  const { roles, closed, title } = section, open = roles.filter(one => one.state !== 'closed').length
  return (
    <section aria-label={title}>
      <div className="flex min-h-11 items-center justify-between gap-3 border-b border-line">
        <h2 className="flex min-w-0 items-center text-[17px] font-bold">
          <button type="button" aria-expanded={isOpen} aria-label={`Rôles de ${title}`} onClick={onToggle} className="-ml-2 flex size-9 shrink-0 items-center justify-center text-sm">{isOpen ? '▾' : '▸'}</button>
          {section.href ? <a href={section.href} className="truncate hover:underline">{title}</a> : title}
        </h2>
        <p className="flex shrink-0 gap-4 text-[13px] text-mute">
          {SAID.map(([state, said]) => {
            const count = countOf(roles, state)
            return count > 0 && <span key={state} className={cn(stateText(state), state === 'idle' && 'hidden font-normal lg:inline')}>{count} {said(count)}</span>
          })}
          <span className="hidden sm:inline">{roles.length ? `${open} ouvert${open > 1 ? 's' : ''} sur ${roles.length}` : 'aucun rôle'}</span>
        </p>
      </div>
      {isOpen && (
        <>
          <ul>{section.lines.map(one => <RoleRow key={one.role.name} {...one} />)}</ul>
          {closed.length > 0 && (
            <p className="py-2.5 text-[13px] text-mute lg:px-1.5">
              {closed.length} fermé{closed.length > 1 && 's'} : {closed.map((one, at) => (
                <span key={one.name}>{at > 0 && ', '}<Link to={roleLink(one.name)} className="hover:underline">{one.name}</Link></span>
              ))}
            </p>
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
  const folded = useFolded(), roles = everyRole(team)
  const filters: [Filter, string][] = [
    ['all', 'Tout'], ['waiting', "T'attendent"], ['working', 'Au travail'], ['idle', 'Au repos'], ['closed', 'Fermés'],
  ]
  const isTree = filter === 'all' && !query.trim()
  const sections = sectionsOf(team.projects, team.strays, filter, query)
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
        <div role="group" aria-label="Rôles à montrer" className="-mx-4 flex gap-1.5 overflow-x-auto px-4 [scrollbar-width:none] lg:mx-0 lg:px-0">
          {filters.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={filter === id && !query} onClick={() => { setFilter(id); setQuery('') }}
              className="min-h-11 rounded-full bg-card px-3.5 text-[13px] font-semibold whitespace-nowrap aria-pressed:bg-primary aria-pressed:text-on-primary lg:min-h-8">
              {id !== 'all' && <Dot state={id} className="mr-1.5" />}{label}{id !== 'all' && ` ${countOf(roles, id)}`}
            </button>
          ))}
        </div>
        <input type="search" value={query} onChange={event => setQuery(event.target.value)} aria-label="Aller à un rôle" placeholder="Aller à un rôle"
          className="h-11 rounded-full border border-line bg-desk px-4 text-base lg:h-9 lg:w-64 lg:text-sm" />
      </div>
      {sections.map(one => (
        <ProjectSection key={one.name} section={one} isOpen={!isTree || !folded.names.includes(one.name)} onToggle={() => folded.toggle(one.name)} />
      ))}
      {!sections.length && <p className="py-10 text-center text-mute">{query ? 'Aucun rôle de ce nom.' : 'Aucun rôle dans cet état.'}</p>}
    </div>
  )
}
