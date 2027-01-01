import { useLayoutEffect, useRef } from 'react'
import { Link } from 'react-router'
import { useGesture, useTask } from '@/api/tasks'
import { Pending } from '@/components/Shell'
import { roleLink, shortNumber } from '@/lib/roles'
import { factsOf, nameOf, PERSON, type WholeTask } from '@/lib/tasks'
import { lasting } from '@/lib/time'
import { Resume } from './Resume'
import { TaskAct, TaskWrite } from './TaskAct'
import { TaskSettings } from './TaskSettings'
import { TaskAsked, TaskBefore, TaskSteps, TaskTalk } from './TaskTalk'

const Who = ({ name }: { name: string | null }) => (name && name !== PERSON ? <Link to={roleLink(name)} className="font-semibold text-ink hover:underline">{name}</Link> : <b className="text-ink">{nameOf(name)}</b>)

type Back = { to: string; said: string }

function Open({ task, today, search, back }: { task: WholeTask; today: string; search: string; back: Back }) {
  const act = useGesture(task.id), error = useRef<HTMLParagraphElement>(null)
  const isHers = task.assignee === PERSON && task.status === 'ouverte'
  useLayoutEffect(() => { if (act.error) error.current?.scrollIntoView?.({ block: 'nearest' }) }, [act.error])
  const state = task.status === 'faite' ? 'Faite' : task.status === 'abandonnee' ? 'Abandonnée' : isHers ? 'À ton tour' : null
  const facts = factsOf(task, today).slice(task.group === null ? 1 : 2)
  return (
    <>
      <title>{`${task.subject} · yah`}</title>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-8 lg:px-7 lg:pt-5"><div className="flex max-w-3xl flex-col gap-6">
        <header className="flex flex-col gap-1.5">
          <Link to={back.to} className="-ml-1 flex min-h-11 items-center self-start pr-3 text-sm font-semibold text-mute lg:hidden">‹ {back.said}</Link>
          {task.whole && <Link to={`/taches/${task.whole.id}${search}`} className="text-[13px] text-mute hover:underline">Étape de : {task.whole.subject}</Link>}
          <h1 className="text-xl leading-snug font-bold tracking-tight wrap-anywhere lg:text-2xl">{task.subject}</h1>
          <p className="text-[13px] text-mute">
            {state && <b className={isHers ? 'text-wait' : 'text-ink'}>{state} · </b>}
            <span title={`n° ${task.id}`}>{shortNumber(task.id)}</span> · de <Who name={task.author} />{task.assignee && task.assignee !== task.author && <> pour <Who name={task.assignee} /></>}{task.partner && <>, avec <Who name={task.partner} /></>}
            {task.group && task.group !== '_' && <> · {task.group}</>}
            {facts.map(one => <span key={one.text} className={one.isLate ? 'font-semibold text-fail' : undefined}> · {one.text}</span>)}
          </p>
        </header>
        {task.can.includes('resume') && (
          <div className={task.stoppedSince !== null ? 'flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-card px-4 py-3 text-sm' : 'flex'}>
            {task.stoppedSince !== null && <p className="min-w-0 flex-1 basis-60"><b>{task.assignee}</b> n'y travaille plus depuis {lasting(task.stoppedSince)}. Tu n'as rien à faire, sauf si tu veux le relancer.</p>}
            <Resume key={task.id} id={task.id} subject={task.subject} />
          </div>
        )}
        {task.turnId === null ? <TaskTalk messages={task.messages} /> : <TaskAsked messages={task.messages} turnId={task.turnId} />}
        {task.turnId !== null && <TaskBefore messages={task.messages} turnId={task.turnId} />}
        <div className="flex flex-col gap-2 empty:hidden">
          <TaskAct task={task} act={act} today={today} />
          {act.error && <p ref={error} role="alert" className="text-sm text-fail">Rien n'est fait : {act.error.message}</p>}
        </div>
        <TaskSteps task={task} search={search} />
        <TaskSettings task={task} act={act} />
      </div></div>
      <TaskWrite task={task} act={act} />
    </>
  )
}

/** Une tâche entière : ce qui s'y est dit, ce qu'elle peut y faire, et ses réglages. `search` : les filtres de la liste, gardés au retour. */
export function TaskView({ id, today, search, back = { to: `/taches${search}`, said: 'Tâches' } }: { id: number; today: string; search: string; back?: Back }) {
  const { data: task, error } = useTask(id)
  if (!task) return <div><Link to={back.to} className="flex min-h-11 items-center px-4 text-sm font-semibold text-mute lg:hidden">‹ {back.said}</Link><Pending error={error} /></div>
  return <Open key={id} task={task} today={today} search={search} back={back} />
}
