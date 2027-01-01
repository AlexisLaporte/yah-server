import { TaskLink } from '@/components/task/TaskLink'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { Team } from '@/api/queries'
import { Dot } from '@/components/State'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import { roleLink, shortNumber, STATE_NAMES } from '@/lib/roles'
import { lasting } from '@/lib/time'
import { at } from '@/lib/place'

const Block = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="flex flex-col"><h2 className="border-b border-line pb-1 text-sm font-bold">{title}</h2>{children}</section>
)
const ROW = 'flex min-h-11 items-center justify-between gap-3 border-b border-hair py-2'

export function Around({ team }: { team: Team }) {
  return (
    <>
      {team.priorities.length > 0 && (
        <Block title="Tes priorités">
          {team.priorities.map(one => (
            <div key={one.id} className={ROW}>
              <span className="min-w-0">
                <TaskLink id={one.id} className="line-clamp-2 hover:underline">★ {one.subject}</TaskLink>
                <span className="text-[13px] text-mute">
                  {shortNumber(one.id)} · <Link to={roleLink(one.role)} className="hover:underline">{one.role}</Link>
                  {one.starredBy && one.starredBy !== 'personne' && ` · étoile posée par ${one.starredBy}`}
                </span>
              </span>
            </div>
          ))}
        </Block>
      )}
      {team.alone.length > 0 && (
        <Block title="Sessions sans rôle">
          {team.alone.map(one => (
            <div key={one.sid} className={ROW}>
              <span className="flex items-center gap-2"><Dot state={one.state} />{one.name ?? one.sid.slice(0, 8)}<span className="text-[13px] text-mute">{STATE_NAMES[one.state]} · {one.machine}</span></span>
              {one.link && <a href={one.link} target="_blank" rel="noopener" className="text-sm font-semibold">Ouvrir ›</a>}
            </div>
          ))}
        </Block>
      )}
      <Block title="Machines">
        {team.machines.map(one => (
          <div key={one.name} className={ROW}>
            <span className="flex items-center gap-2">
              <span aria-hidden className={cn('size-2 rounded-full', one.isMute ? 'bg-fail' : 'bg-ok')} />{one.name}
              <span className="text-[13px] text-mute">{one.open} ouverte{one.open > 1 && 's'}{one.mod && ` · extension ${one.mod}`}</span>
            </span>
            <span className="text-[13px] text-mute">{one.isMute ? `muette depuis ${lasting(one.publishedAt)}` : 'publie'}</span>
          </div>
        ))}
      </Block>
      <div className="flex flex-wrap gap-2">
        <Button asChild><a href={at('/reglages')}>Réglages</a></Button>
      </div>
    </>
  )
}
