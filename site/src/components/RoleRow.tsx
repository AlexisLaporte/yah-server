import type { CSSProperties } from 'react'
import { Link } from 'react-router'
import type { Role } from '@/api/queries'
import { cn } from '@/lib/cn'
import { countsSaid, initials, roleLink, STATE_NAMES, stateOf, talkLink, waitsSaid } from '@/lib/roles'
import { lasting } from '@/lib/time'
import { Badge, stateText } from './State'

/** Un rôle : qui, son état, sa tâche en cours, où il tourne. La ligne entière mène à sa page. */
export function RoleRow({ role, depth = 0, boss = null }: { role: Role; depth?: number; boss?: string | null }) {
  const state = stateOf(role), screen = role.sessions.find(one => one.hasScreen)
  const more = [countsSaid(role), waitsSaid(role)].filter(Boolean).join(' · ')
  return (
    <li style={{ '--depth': depth } as CSSProperties} className="relative ml-[calc(var(--depth)*1rem)] flex gap-3 border-b border-hair py-2.5 hover:bg-card lg:ml-0 lg:grid lg:min-h-14 lg:grid-cols-[17rem_11rem_minmax(0,1fr)_4.5rem_10rem] lg:items-center lg:gap-4 lg:px-1.5 lg:py-1.5">
      <span className="flex min-w-0 shrink-0 items-start gap-3 lg:items-center lg:pl-[calc(var(--depth)*1.6rem)]">
        {depth > 0 && <span aria-hidden className="-mt-2.5 hidden h-3.5 w-3 shrink-0 rounded-bl border-b-2 border-l-2 border-line lg:block" />}
        <Badge state={state}>{initials(role.name)}</Badge>
        <Name role={role} boss={boss} className="hidden lg:block" />
      </span>
      <div className="min-w-0 flex-1 lg:contents">
        <Name role={role} boss={boss} className="lg:hidden" />
        <p className="text-[13px] whitespace-nowrap">
          <span className={stateText(state)}>{STATE_NAMES[state]}</span>
          {role.since !== null && <span className="ml-1.5 text-mute">{lasting(role.since)}</span>}
        </p>
        <div className="min-w-0">
          {role.current
            ? <p className={cn('truncate text-sm', role.current.urgency === 'high' && 'text-fail')}>{role.current.starred && '★ '}{role.current.subject}</p>
            : <p className="hidden text-[13px] text-mute lg:block">aucune tâche en cours</p>}
          {more && <p className="truncate text-[13px] text-mute">{more}</p>}
        </div>
        <span className="hidden truncate text-[13px] text-mute lg:block">{role.machine}</span>
        <span className="relative hidden justify-end gap-3.5 text-[13px] font-semibold lg:flex">
          {role.sessions.length > 0 && <Link to={talkLink(role.name)} aria-label={`Conversation de ${role.name}`} className="py-2 hover:underline">Conversation</Link>}
          {screen && <Link to={`/ecran/${screen.sid}`} aria-label={`Écran de ${role.name}`} className="py-2 hover:underline">Écran</Link>}
        </span>
      </div>
    </li>
  )
}

const Name = ({ role, boss, className }: { role: Role; boss: string | null; className: string }) => (
  <span className={cn('min-w-0', className)}>
    <Link to={roleLink(role.name)} className="block truncate font-semibold after:absolute after:inset-0">{role.name}</Link>
    {boss && <span className="block truncate text-[13px] text-mute">sous {boss}</span>}
  </span>
)
