import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import { type Group, useGroup } from '@/api/groups'
import { useIsHome, useMembers } from '@/api/members'
import type { Project, Team } from '@/api/queries'
import { useTasks } from '@/api/tasks'
import { Pending } from '@/components/Shell'
import { Badge, stateText } from '@/components/State'
import { Button } from '@/components/ui/button'
import { TaskRow } from '@/components/task/TaskRow'
import { initials, type Line, roleLink, shownState, STATE_NAMES, talkLink, treeOf } from '@/lib/roles'
import { partsOf, type Part } from '@/lib/tasks'
import { dayOf, lasting } from '@/lib/time'
import { at, hasSuite } from '@/lib/place'
import { tint } from '@/lib/tint'
import { NewTask } from './NewTask'
import { People } from './People'
import { Reopen, Settings } from './Settings'
import { Texts } from './Texts'

const TABS = [['', 'Tâches'], ['membres', 'Membres'], ['but', 'But et règles'], ['reglages', 'Réglages']] as const

const Section = ({ title, count, children }: { title: string; count: number; children: ReactNode }) => (
  <section aria-label={title}><h2 className="border-b border-line pb-1.5 text-sm font-bold">{title} <span className="font-normal text-mute">{count}</span></h2>{children}</section>
)

function Tasks({ group }: { group: string }) {
  const mine = useTasks({ which: 'mine', group, q: '' }), open = useTasks({ which: 'open', group, q: '' }), closed = useTasks({ which: 'closed', group, q: '' })
  const failed = mine.error ?? open.error ?? closed.error, today = dayOf(new Date()), search = `?groupe=${encodeURIComponent(group)}`
  if (failed || !mine.data || !open.data || !closed.data) return <Pending error={failed} />
  const of = (found: typeof mine) => found.data!.pages.flatMap(one => one.tasks)
  const hers = of(mine), parts: (Part & { view?: string })[] = [
    { title: "T'attendent", tasks: hers.filter(one => one.column !== 'dated'), view: '&voir=toi' },
    ...partsOf([...of(open), ...hers.filter(one => one.column === 'dated')], 'open'), { title: 'Finies', tasks: of(closed).slice(0, 5), view: '&voir=finies' },
  ].filter(one => one.tasks.length)
  if (!parts.length) return <p className="py-10 text-center text-mute">Aucune tâche dans ce groupe.</p>
  return parts.map(({ title, tasks, view = '', isFolded }) => (
    <details key={title} open={!isFolded || undefined}>
      <summary className="flex min-h-11 cursor-pointer items-center gap-1.5 border-b border-line text-sm font-bold">
        {title} {view !== '&voir=finies' && <span className="font-normal text-mute">{tasks.length}</span>}
        {view === '&voir=finies' && <Link to={`/taches${search}${view}`} className="ml-auto flex min-h-11 items-center font-semibold text-mute hover:underline">Toutes ›</Link>}
      </summary>
      <ul>{tasks.map(one => <TaskRow key={one.id} task={one} to={`/taches/${one.id}${search}${view}`} today={today} isInGroup />)}</ul>
    </details>
  ))
}

/** Un agent, en retrait sous son chef : son état et sa tâche. Sa ligne mène à sa conversation ; fermé, à ses tâches. */
function Agent({ role, depth }: Line) {
  const state = shownState(role)
  return (
    <li style={{ paddingLeft: `${Math.min(depth, 3)}rem` }}>
      <Link to={role.sessions.length ? talkLink(role.name) : roleLink(role.name)} className="flex min-h-14 items-center gap-3 border-b border-hair py-2 hover:bg-card">
        <Badge state={state}>{initials(role.name)}</Badge>
        <span className="min-w-0 flex-1">
          <b className="block wrap-anywhere">{role.name}</b>
          {role.longName && <span className="block truncate text-[13px]">{role.longName}</span>}
          <span className="line-clamp-2 text-[13px] text-mute"><span className={stateText(state)}>{STATE_NAMES[state]}</span>{role.since !== null && ` · ${lasting(role.since)}`}{role.current && ` · ${role.current.subject}`}</span>
        </span>
      </Link>
    </li>
  )
}

/** Les agents, chacun sous son chef ; puis les personnes, chacune à sa place. */
function Members({ group, team }: { group: Project; team: Team }) {
  const { lines, closed } = treeOf(group.roles), isHome = useIsHome(), found = useMembers(team.hasAccount && isHome), today = dayOf(new Date())
  return (
    <>
      <Section title="Agents" count={group.roles.length}>
        <ul>{[...lines, ...closed.map(role => ({ role, depth: 0, boss: null }))].map(one => <Agent key={one.role.name} {...one} />)}</ul>
        {!group.roles.length && <p className="py-3 text-mute">Aucun agent dans ce groupe.</p>}
        {hasSuite() ? <Button asChild className="mt-3"><Link to={`/groupe/${encodeURIComponent(group.name)}/agent`}>Ajouter un agent</Link></Button>
          : isHome && <Button asChild className="mt-3"><a href={at(`/projet/${encodeURIComponent(group.name)}/role`)}>Ajouter un agent</a></Button>}
      </Section>
      {found.error && <p role="alert" className="text-sm text-fail">Les personnes du groupe n'ont pas pu être lues : {found.error.message}</p>}
      {found.data && <People found={found.data} group={group.name} me={team.person} today={today} />}
    </>
  )
}

/** Un groupe : ses tâches, ses membres, ses textes et ses réglages. `project` : ses agents, tant qu'il n'est pas archivé. */
export function GroupView({ name, project, team }: { name: string; project: Project | undefined; team: Team }) {
  const { data: group, error } = useGroup(name), [params, setParams] = useSearchParams(), tab = params.get('voir') ?? ''
  const isThere = group?.isActive && project
  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-8 lg:px-7 lg:pt-5">
      <title>{`${name} · yah`}</title>
      <div className="flex max-w-3xl flex-col gap-5">
        <header>
          <Link to="/groupe" className="-ml-1 flex min-h-11 w-fit items-center pr-3 text-sm font-semibold text-mute lg:hidden">‹ Groupes</Link>
          <h1 className="text-xl font-bold tracking-tight wrap-anywhere lg:text-2xl" style={tint(group?.color)}>{name}</h1>
          {project?.about && <p className="mt-0.5 line-clamp-3 text-mute">{project.about}</p>}
          {isThere && (
            <div role="group" aria-label="Ce qui se montre" className="-mx-4 mt-1 flex gap-5 overflow-x-auto border-b border-line px-4 text-sm font-semibold [scrollbar-width:none] lg:mx-0 lg:px-0">
              {TABS.map(([id, said]) => <button key={id} type="button" aria-pressed={tab === id} onClick={() => setParams(id ? { voir: id } : {}, { replace: true })} className="min-h-11 shrink-0 border-b-2 border-transparent text-mute aria-pressed:border-ink aria-pressed:text-ink">{said}</button>)}
            </div>
          )}
        </header>
        {!group ? <Pending error={error} /> : !group.isActive ? <Reopen group={group} /> : project && <Shown tab={tab} group={group} project={project} team={team} />}
      </div>
    </div>
  )
}

function Shown({ tab, group, project, team }: { tab: string; group: Group; project: Project; team: Team }) {
  if (tab === 'membres') return <Members group={project} team={team} />
  if (tab === 'but') return <Texts group={group} />
  if (tab === 'reglages') return <Settings group={group} />
  return <>{group.can.includes('task') && <NewTask group={group} project={project} />}<Tasks group={group.name} /></>
}
