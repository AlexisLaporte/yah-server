import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { Team } from '@/api/queries'
import { Dot } from '@/components/State'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import { everyRole, roleLink, shortNumber, STATE_NAMES, talkLink } from '@/lib/roles'
import { lasting } from '@/lib/time'

const Block = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="flex flex-col"><h2 className="border-b border-line pb-1 text-sm font-bold">{title}</h2>{children}</section>
)
const ROW = 'flex min-h-11 items-center justify-between gap-3 border-b border-hair py-2'

/** Ce qui attend la personne : les demandes de sa boîte, les questions posées à l'écran d'une session, et ce qu'elle n'a pas lu. */
export function Awaiting({ team }: { team: Team }) {
  const asked = team.awaiting.filter(one => one.isAsked), news = team.awaiting.length - asked.length
  const stopped = everyRole(team).filter(one => one.sessions.some(each => each.state === 'waiting'))
  if (!team.awaiting.length && !stopped.length) return null
  const count = asked.length + stopped.length
  return (
    <section aria-labelledby="awaiting" className={cn('rounded-xl border px-4 py-2.5', count ? 'border-wait-dot' : 'border-line')}>
      {count > 0 && <h2 id="awaiting" className="text-sm font-bold text-wait">T'attendent <span className="font-normal">{count}</span></h2>}
      {asked.map(one => (
        <a key={one.id} href={`/boite/${one.id}`} className="flex min-h-11 items-center justify-between gap-3 py-1.5 hover:underline">
          <span className="min-w-0">
            <span className="line-clamp-2 font-semibold">{one.subject}</span>
            <span className="text-[13px] text-mute">{one.blocking && <span className="font-semibold text-fail">bloqué · </span>}{one.author ?? 'sans rôle'} · {shortNumber(one.id)} · {lasting(one.at)}</span>
          </span>
          <span className="text-[13px] font-semibold whitespace-nowrap">Répondre ›</span>
        </a>
      ))}
      {stopped.map(one => (
        <Link key={one.name} to={talkLink(one.name)} className="flex min-h-11 items-center justify-between gap-3 py-1.5 hover:underline">
          <span className="min-w-0"><span className="font-semibold">{one.name}</span> <span className="text-[13px] text-mute">une question à l'écran de sa session</span></span>
          <span className="text-[13px] font-semibold whitespace-nowrap">Voir ›</span>
        </Link>
      ))}
      {news > 0 && <a href="/boite" id={count ? undefined : 'awaiting'} className="flex min-h-9 items-center text-[13px] font-semibold hover:underline">{news} message{news > 1 && 's'} à lire dans ta boîte ›</a>}
    </section>
  )
}

export function Around({ team }: { team: Team }) {
  return (
    <>
      {team.priorities.length > 0 && (
        <Block title="Tes priorités">
          {team.priorities.map(one => (
            <div key={one.id} className={ROW}>
              <span className="min-w-0">
                <a href={`/demande/${one.id}`} className="line-clamp-2 hover:underline">★ {one.subject}</a>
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
        <Button asChild><a href="/projets/nouveau">Nouveau projet</a></Button>
        <Button asChild><a href="/archives">Projets archivés · {team.archivedProjects}</a></Button>
        <Button asChild><a href="/reglages">Réglages</a></Button>
      </div>
    </>
  )
}
