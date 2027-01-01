import { TaskLink } from '@/components/task/TaskLink'
import { useParams } from 'react-router'
import { type Passed, useRole, useTeam } from '@/api/queries'
import { useResumable } from '@/api/tasks'
import { Halted } from '@/components/Awaiting'
import { QuestionCard } from '@/components/Questions'
import { RoleHead } from '@/components/RoleHead'
import { RoleRow } from '@/components/RoleRow'
import { Pending, Shell } from '@/components/Shell'
import { TaskList } from '@/components/TaskList'
import { WriteTo } from '@/components/WriteTo'
import { everyRole, shortNumber, waitsSaid } from '@/lib/roles'
import { dayOf, lasting } from '@/lib/time'
import { at, PLACE, hasEnd, hasSide } from '@/lib/place'
import { AgentPanes } from '@/components/agent/AgentPanes'
import { cn } from '@/lib/cn'

/** Les tâches d'un agent : ce qu'il demande, ce qui l'arrête, ce qu'il fait et fera, ce qu'il attend et ce qu'il a fini. */
export function RolePage() {
  const name = useParams().role!
  const team = useTeam().data
  const { data: page, error } = useRole(name), resumable = useResumable(name)
  if (!page) return <Shell><Pending error={error} /></Shell>
  const { role, stopped } = page, crew = team ? everyRole(team).filter(one => one.manager === role.name) : []
  const isStopped = stopped.length > 0, doing = isStopped ? [] : page.now.filter(one => one.id === role.current?.id)
  const next = page.now.filter(one => one.id !== role.current?.id)
  const isEmpty = !isStopped && !page.questions.length && !page.now.length && !page.later.length && !page.news.length && !page.waiting.length
  return (
    <Shell>
      <title>{`${role.name} · yah`}</title>
      <AgentPanes current={name}>
      <RoleHead page={page} tab="tasks" />
      <div className="@container flex-1 overflow-y-auto px-4 pb-8 lg:px-8">
        <div className={cn('grid gap-x-12', hasSide() ? '@4xl:grid-cols-[minmax(0,1fr)_22rem]' : 'lg:grid-cols-[minmax(0,1fr)_24rem]')}>
          <div className="min-w-0">
            {page.questions.length > 0 && <div className="flex flex-col gap-3 pt-5">{page.questions.map(one => <QuestionCard key={one.id} question={one} />)}</div>}
            <Halted stopped={stopped} today={dayOf(new Date())} />
            {isEmpty && <p className="pt-5 text-mute">Aucune tâche pour l'instant.</p>}
            <TaskList title="En cours" tasks={doing} resumable={resumable} />
            {waitsSaid(role) && <p className="pt-1 text-[13px] text-mute">{waitsSaid(role)}</p>}
            <TaskList title="À faire" tasks={next} resumable={resumable} />
            <TaskList title="Plus tard" tasks={page.later} resumable={resumable} />
            <Threads title="Il attend" threads={page.waiting} />
            <Threads title="Pas encore lu par lui" threads={page.news} isFolded />
            <Threads title="Fini récemment" threads={page.closed} isFolded />
            {/* Page du serveur, aux liens nus : pas sous le préfixe d'une organisation. */}
            {page.closed.length > 0 && (!PLACE || hasEnd()) && <p className="pt-3 text-[13px]"><a href={at(`${hasEnd() ? '/taches?voir=finies&' : '/historique?'}role=${encodeURIComponent(role.name)}`)} className="font-semibold hover:underline">Toute son activité ›</a></p>}
          </div>
          <aside aria-label="Lui donner une tâche" className="-mx-4 pt-4 lg:mx-0">
            <WriteTo role={role} />
          </aside>
        </div>
        {crew.length > 0 && (
          <section className="pt-6">
            <h2 className="border-b border-line pb-1 text-sm font-bold">Son équipe <span className="font-normal text-mute">{crew.length}</span></h2>
            <ul>{crew.map(one => <RoleRow key={one.name} role={one} />)}</ul>
          </section>
        )}
      </div>
      </AgentPanes>
    </Shell>
  )
}

const HEAD = 'border-b border-line pt-4 pb-1 text-sm font-bold'

/** Des fils où il n'a rien à faire maintenant. */
function Threads({ title, threads, isFolded }: { title: string; threads: Passed[]; isFolded?: boolean }) {
  if (!threads.length) return null
  const count = <span className="font-normal text-mute">{threads.length}</span>
  const rows = threads.map(one => (
    <TaskLink key={one.id} id={one.id} className="flex min-h-13 flex-col justify-center border-b border-hair py-2 hover:bg-card">
      <span className="line-clamp-2">{one.subject}</span>
      {one.said && <span className="line-clamp-2 text-sm text-mute">{one.said}</span>}
      <span className="text-[13px] text-mute">{shortNumber(one.id)}{one.who && ` · ${one.who === 'personne' ? 'toi' : one.who}`} · {lasting(one.at)}</span>
    </TaskLink>
  ))
  if (isFolded) return <details><summary className={`${HEAD} flex min-h-11 cursor-pointer items-end gap-1.5`}>{title} {count}<span className="ml-auto text-[13px] font-normal text-mute">montrer ›</span></summary>{rows}</details>
  return <section><h2 className={HEAD}>{title} {count}</h2>{rows}</section>
}
