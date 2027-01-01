import { Link } from 'react-router'
import { cn } from '@/lib/cn'
import { factsOf, type Task } from '@/lib/tasks'
import { Resume } from './Resume'

const BARS = { high: 'bg-fail', medium: 'bg-wait-dot', low: 'bg-transparent' }

/** Une tâche dans une liste : son sujet, puis qui la porte et ce qui presse. */
export function TaskRow({ task, to, today, isCurrent = false, isInGroup = false }: { task: Task; to: string; today: string; isCurrent?: boolean; isInGroup?: boolean }) {
  const isClosed = task.status !== 'ouverte'
  return (
    <li className="flex items-center border-b border-hair">
      <Link to={to} aria-current={isCurrent ? 'true' : undefined} className="flex min-h-14 min-w-0 flex-1 gap-2.5 py-2.5 pr-4 hover:bg-card lg:aria-[current]:bg-card">
        <span aria-hidden className={cn('w-[3px] shrink-0 rounded-r', !isClosed && BARS[task.urgency])} />
        <span className="min-w-0 flex-1">
          <span className={cn('line-clamp-2 wrap-anywhere', isClosed && 'text-mute')}>{task.starred && <span title="Priorité">★ </span>}{task.subject}</span>
          <span className="block text-[13px] text-mute">
            {factsOf(task, today, isInGroup).map((one, at) => <span key={at}>{at > 0 && ' · '}<span className={cn(one.isLate && 'font-semibold text-fail')}>{one.text}</span></span>)}
          </span>
          {task.excerpt && <span className="line-clamp-2 text-[13px] wrap-anywhere">{task.excerpt}</span>}
        </span>
      </Link>
      {!isClosed && task.can.includes('resume') && <span className="shrink-0 py-1 pr-3"><Resume id={task.id} subject={task.subject} /></span>}
    </li>
  )
}
