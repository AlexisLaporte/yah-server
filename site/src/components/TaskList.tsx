import { TaskLink } from '@/components/task/TaskLink'
import type { Listed, Step } from '@/api/queries'
import { cn } from '@/lib/cn'
import { shortNumber } from '@/lib/roles'
import { Dot, stateText } from './State'
import { Resume } from './task/Resume'

const isClosed = (step: Step) => step.tone === 'done' || step.tone === 'dropped'

function StepLine({ step }: { step: Step }) {
  const live = step.tone === 'working' || step.tone === 'waiting' ? step.tone : null
  return (
    <li>
      <TaskLink id={step.id} className="flex min-h-11 gap-2.5 py-1.5 hover:bg-card">
        <span className="flex w-3 shrink-0 justify-center pt-1.5">
          {step.tone === 'done' ? <span aria-hidden className="-mt-1.5 text-run">✓</span> : <Dot state={live ?? (step.tone === 'dropped' ? 'idle' : 'closed')} />}
        </span>
        <span className="min-w-0">
          <span className={cn('line-clamp-2 text-sm', isClosed(step) && 'text-mute')}>{step.subject}</span>
          <span className="text-[13px] text-mute">{step.role} · <span className={live ? stateText(live) : undefined}>{step.said}</span></span>
        </span>
      </TaskLink>
    </li>
  )
}

/** Les étapes d'une demande, repliées : leur avancement, et si l'une attend la personne. */
function Steps({ steps }: { steps: Step[] }) {
  const closed = steps.filter(isClosed).length, plural = closed > 1 ? 's' : ''
  return (
    <details className="pb-2">
      <summary className="cursor-pointer py-1 text-[13px] text-mute">
        {closed} étape{plural} sur {steps.length} finie{plural}
        {steps.some(one => one.tone === 'waiting') && <span className={stateText('waiting')}> · une étape t'attend</span>}
        <span aria-hidden className="mt-1.5 block h-1 overflow-hidden rounded-full bg-hair">
          <span className="block h-full bg-run" style={{ width: `${100 * closed / steps.length}%` }} />
        </span>
      </summary>
      <ul className="mt-1 ml-1 border-l-2 border-hair pl-2">{steps.map(one => <StepLine key={one.id} step={one} />)}</ul>
    </details>
  )
}

export function TaskList({ title, tasks, current, resumable }: { title: string; tasks: Listed[]; current?: number; resumable?: Set<number> }) {
  if (!tasks.length) return null
  return (
    <section>
      <h2 className="border-b border-line pt-4 pb-1 text-sm font-bold">{title} <span className="font-normal text-mute">{tasks.length}</span></h2>
      {tasks.map(one => (
        <div key={one.id} className="border-b border-hair">
          <div className="flex items-center gap-3">
          <TaskLink id={one.id} className="flex min-h-13 min-w-0 flex-1 flex-col justify-center py-2 hover:bg-card">
            <span className="line-clamp-2">{one.starred && '★ '}{one.subject}</span>
            {one.whole && <span className="truncate text-[13px] text-mute">étape de : {one.whole.subject} ({one.whole.role})</span>}
            <span className="text-[13px] text-mute">
              {shortNumber(one.id)}{one.priority === 'P1' && ' · urgent'}{one.due && ` · pour le ${one.due.slice(8)}/${one.due.slice(5, 7)}`}{one.id === current && ' · en cours'}
            </span>
          </TaskLink>
          {resumable?.has(one.id) && <Resume id={one.id} subject={one.subject} />}
          </div>
          {one.steps.length > 0 && <Steps steps={one.steps} />}
        </div>
      ))}
    </section>
  )
}
