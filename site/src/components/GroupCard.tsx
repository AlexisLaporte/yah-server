import type { Project } from '@/api/queries'
import { cn } from '@/lib/cn'
import { shownState } from '@/lib/roles'
import { tint } from '@/lib/tint'
import { at } from '@/lib/place'

const SHOWN = 6
const many = (count: number, one: string) => `${count} ${one}${count > 1 ? 's' : ''}`

/** Un groupe : ce qu'il vise, ce qui presse, et ses agents. La carte entière mène à ses tâches. */
export function GroupCard({ group }: { group: Project }) {
  const asks = group.roles.reduce((sum, one) => sum + one.asks, 0), more = group.roles.length - SHOWN
  return (
    <a href={at(`/projet/${encodeURIComponent(group.name)}`)} className="flex flex-col gap-2.5 rounded-2xl border border-line p-4 hover:border-ink lg:p-5">
      <span><b className="block text-[17px] wrap-anywhere" style={tint(group.color)}>{group.title}</b>{group.about && <span className="line-clamp-2 text-mute">{group.about}</span>}</span>
      <span className="flex flex-wrap gap-x-4 text-[13px]">
        {asks > 0 && <span className="font-semibold text-wait">{many(asks, 'chose')} pour toi</span>}
        {group.stopped > 0 && <span className="text-mute">{group.stopped} sans activité</span>}
        <span className="text-mute">{group.tasks ? many(group.tasks, 'tâche') : 'aucune tâche'}</span>
      </span>
      {group.roles.length > 0 && (
        <span className="mt-auto flex flex-wrap gap-1.5 text-[13px]">
          {group.roles.slice(0, SHOWN).map(one => (
            <span key={one.name} className={cn('rounded-md bg-card px-2 py-0.5', shownState(one) === 'closed' && 'text-mute')}>{one.name}</span>
          ))}
          {more > 0 && <span className="py-0.5 text-mute">et {many(more, 'autre')}</span>}
        </span>
      )}
    </a>
  )
}
