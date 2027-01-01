import { useDeferredValue, useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { useTeam } from '@/api/queries'
import { useTasks } from '@/api/tasks'
import { Chip, Panes } from '@/components/Panes'
import { Frame, Pending } from '@/components/Shell'
import { TaskRow } from '@/components/task/TaskRow'
import { TaskView } from '@/components/task/TaskView'
import { Button } from '@/components/ui/button'
import { partsOf, type Task, type Which } from '@/lib/tasks'
import { hasEnd } from '@/lib/place'
import { dayOf } from '@/lib/time'

const VIEWS: [string, Which, string][] = [['', 'open', 'En cours'], ['toi', 'mine', 'Pour toi'], ['finies', 'closed', 'Finies']]
const EMPTY: Record<Which, string> = { open: 'Aucun agent ne porte de tâche ici.', mine: "Rien ne t'attend ici.", closed: "Rien de fini pour l'instant." }
const SELECT = 'min-h-11 min-w-0 rounded-full border border-line bg-desk px-3 text-base lg:min-h-9 lg:text-sm'
const isWide = () => window.matchMedia('(min-width: 64rem)').matches

/** Ce qui est fini, jour par jour. */
function byDay(tasks: Task[]) {
  const days = new Map<string, Task[]>()
  for (const one of tasks) {
    const day = new Date(one.closedAt ?? one.at).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })
    days.set(day, [...(days.get(day) ?? []), one])
  }
  return [...days].map(([day, held]) => ({ title: day.charAt(0).toUpperCase() + day.slice(1), tasks: held, isFolded: false }))
}

function List({ tasks, which, current, search, today }: { tasks: Task[]; which: Which; current: number; search: string; today: string }) {
  return (hasEnd() && which === 'closed' ? byDay(tasks) : partsOf(tasks, which)).map(({ title, tasks: held, isFolded }) => (
    <details key={title} open={!isFolded || held.some(one => one.id === current) || undefined}>
      <summary className="flex min-h-11 cursor-pointer items-center gap-1.5 px-4 text-sm font-bold">{title} <span className="font-normal text-mute">{held.length}</span></summary>
      <ul>{held.map(one => <TaskRow key={one.id} task={one} to={`/taches/${one.id}${search}`} today={today} isCurrent={one.id === current} />)}</ul>
    </details>
  ))
}

/** Toutes les tâches : la liste, filtrée par l'adresse, et celle qu'on ouvre. */
export function TasksPage() {
  const team = useTeam().data, navigate = useNavigate(), [params, setParams] = useSearchParams(), current = Number(useParams().number ?? 0)
  const which = VIEWS.find(([id]) => id === (params.get('voir') ?? ''))?.[1] ?? 'open', group = params.get('groupe') ?? ''
  const [q, setQ] = useState(params.get('q') ?? ''), search = params.size ? `?${params}` : '', today = dayOf(new Date())
  // L'activité : ce qui est fini, tâches et infos, qu'on restreint par qui et par état.
  const isActivity = hasEnd() && which === 'closed', role = params.get('role') ?? '', family = params.get('famille') ?? '', status = params.get('etat') ?? ''
  const more = isActivity ? { infos: 'true', ...(role && { role }), ...(family && { family }), ...(status && { status }) } : undefined
  const found = useTasks({ which, group, more, q: useDeferredValue(params.get('q') ?? '') }), tasks = found.data?.pages.flatMap(one => one.tasks) ?? []
  const set = (name: string, value: string) => setParams(now => { if (value) now.set(name, value); else now.delete(name); return now }, { replace: true })
  // La recherche part quand elle cesse de taper.
  useEffect(() => {
    const timer = setTimeout(() => { if (q.trim() !== (params.get('q') ?? '')) set('q', q.trim()) }, 250)
    return () => clearTimeout(timer)
  })
  // Sur un grand écran, la première s'ouvre d'elle-même, une fois : la liste peut ensuite changer d'ordre sans changer ce qui est lu.
  const first = tasks[0]?.id
  useEffect(() => { if (!current && first && !found.isPlaceholderData && isWide()) navigate(`/taches/${first}${search}`, { replace: true }) }, [current, first, found.isPlaceholderData, navigate, search])
  return (
    <Frame current="/taches" count={team?.waiting ?? 0} name={team?.person} hasAccount={!!team?.hasAccount} isConversation={current > 0}>
      {!current && <title>Tâches · yah</title>}
      <Panes label="Tâches" isOpen={current > 0} list={(
        <>
          <div className="flex flex-col gap-2 border-b border-line px-4 pt-4 pb-3">
            <h2 className="text-2xl font-bold tracking-tight">Tâches</h2>
            <div role="group" aria-label="Tâches à montrer" className="flex flex-wrap gap-1.5">{VIEWS.map(([id, one, said]) => <Chip key={id} isOn={one === which} onClick={() => set('voir', id)}>{said}</Chip>)}</div>
            <div className="flex gap-2">
              <input type="search" value={q} onChange={event => setQ(event.target.value)} maxLength={200} aria-label="Filtrer la liste" placeholder="Filtrer" className="min-h-11 min-w-0 flex-1 rounded-full border border-line bg-desk px-4 text-base lg:min-h-9 lg:text-sm" />
              <select value={group} onChange={event => set('groupe', event.target.value)} aria-label="Groupe" className={`${SELECT} w-32`}>
                <option value="">Tous</option>{team?.projects.map(one => <option key={one.name} value={one.name}>{one.title}</option>)}
              </select>
            </div>
            {isActivity && (
              <div className="flex flex-wrap gap-2">
                <select value={family} onChange={event => set('famille', event.target.value)} aria-label="Qui" className={`${SELECT} flex-1`}>
                  <option value="">Tout</option><option value="roles">Entre agents</option><option value="person">Avec toi</option><option value="self">Tâches d'un agent</option>
                </select>
                <select value={status} onChange={event => set('etat', event.target.value)} aria-label="État" className={`${SELECT} flex-1`}>
                  <option value="">Tous les états</option><option value="faite">Faites</option><option value="abandonnee">Abandonnées</option>
                </select>
                {role && <button type="button" onClick={() => set('role', '')} aria-label={`Ne plus se limiter à ${role}`} className="min-h-11 text-sm font-semibold hover:underline">Seulement {role} ✕</button>}
              </div>
            )}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto pb-6">
            {found.data ? <List tasks={tasks} which={which} current={current} search={search} today={today} /> : <Pending error={found.error} />}
            {found.data && !tasks.length && <p className="px-4 py-10 text-center text-mute">{q || group || role || family || status ? 'Aucune tâche ne correspond.' : EMPTY[which]}{which === 'open' && ' Les tiennes sont sous « Pour toi ».'}</p>}
            {found.hasNextPage && <div className="p-4"><Button disabled={found.isFetchingNextPage} onClick={() => found.fetchNextPage()}>Montrer la suite</Button></div>}
          </div>
        </>
      )}>
        {current > 0 ? <TaskView id={current} today={today} search={search} /> : <p className="m-auto p-8 text-mute">{found.data && tasks.length > 0 && 'Choisis une tâche.'}</p>}
      </Panes>
    </Frame>
  )
}
