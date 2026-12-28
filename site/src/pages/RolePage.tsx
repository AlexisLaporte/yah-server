import { useParams } from 'react-router'
import { useRole, useTeam } from '@/api/queries'
import { QuestionCard } from '@/components/Questions'
import { RoleHead } from '@/components/RoleHead'
import { RoleRow } from '@/components/RoleRow'
import { Pending, Shell } from '@/components/Shell'
import { TaskList } from '@/components/TaskList'
import { WriteTo } from '@/components/WriteTo'
import { countsSaid, everyRole, waitsSaid } from '@/lib/roles'

/** La vue d'ensemble d'un rôle : ce qu'il demande, ce qu'il fait, son équipe. */
export function RolePage() {
  const name = useParams().role!
  const team = useTeam().data
  const { data: page, error } = useRole(name)
  if (!page) return <Shell><Pending error={error} /></Shell>
  const { role } = page, crew = team ? everyRole(team).filter(one => one.manager === role.name) : []
  const more = [countsSaid(role), waitsSaid(role)].filter(Boolean).join(' · ')
  return (
    <Shell>
      <title>{`${role.name} · yah`}</title>
      <RoleHead page={page} tab="overview" />
      <div className="flex-1 overflow-y-auto px-4 pb-8 lg:px-8">
        <div className="grid gap-x-12 lg:grid-cols-[minmax(0,1fr)_24rem]">
          <div className="min-w-0">
            {page.questions.length > 0 && <div className="flex flex-col gap-3 pt-5">{page.questions.map(one => <QuestionCard key={one.id} question={one} />)}</div>}
            <section className="pt-5">
              <h2 className="text-sm font-bold">En cours</h2>
              {role.current
                ? <a href={`/demande/${role.current.id}`} className="block py-1 text-[17px] hover:underline">{role.current.starred && '★ '}{role.current.subject}</a>
                : <p className="py-1 text-mute">Aucune tâche en cours.</p>}
              {more && <p className="text-[13px] text-mute">{more}</p>}
            </section>
          </div>
          <aside aria-label="Lui écrire" className="-mx-4 pt-4 lg:mx-0">
            <WriteTo role={role} />
          </aside>
        </div>
        {crew.length > 0 && (
          <section className="pt-6">
            <h2 className="border-b border-line pb-1 text-sm font-bold">Son équipe <span className="font-normal text-mute">{crew.length}</span></h2>
            <ul>{crew.map(one => <RoleRow key={one.name} role={one} />)}</ul>
          </section>
        )}
        <div className="grid gap-x-12 pt-2 lg:grid-cols-2">
          <TaskList title="Maintenant" tasks={page.now} current={role.current?.id} />
          <TaskList title="Plus tard" tasks={page.later} />
        </div>
      </div>
    </Shell>
  )
}
