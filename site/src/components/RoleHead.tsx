import { Link } from 'react-router'
import type { RolePage } from '@/api/queries'
import { at, hasSide, hasSuite } from '@/lib/place'
import { cn } from '@/lib/cn'
import { initials, roleLink, shownState, STATE_NAMES, talkLink } from '@/lib/roles'
import { lasting } from '@/lib/time'
import { DoorSaid, OpenButton } from './Door'
import { Badge, stateText } from './State'
import { Button } from './ui/button'

const TAB = 'flex min-h-11 items-center border-b-2 border-transparent whitespace-nowrap aria-[current]:border-primary aria-[current]:text-ink'

/** Le haut des pages d'un rôle : qui il est, son état, et ses onglets. */
export function RoleHead({ page, tab }: { page: RolePage; tab: 'tasks' | 'talk' | 'sheet' }) {
  const { role, project } = page, session = role.sessions[0], state = shownState(role)
  return (
    <header className="shrink-0 border-b border-line px-4 pt-2 lg:px-8 lg:pt-4">
      <p className={cn('text-[13px] text-mute', hasSide() && 'lg:hidden')}>
        <Link to="/equipe" className="inline-flex min-h-9 items-center font-semibold hover:underline">‹ {hasSide() ? 'Agents' : 'Groupes'}</Link>
        {project && project !== '_' && <> · <a href={at(`/projet/${encodeURIComponent(project)}`)} className="hover:underline">{project}</a></>}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Badge state={state}>{initials(role.name)}</Badge>
        <div className={cn('min-w-0 flex-1', hasSide() && 'basis-52')}>
          <h1 className="truncate text-xl font-bold tracking-tight lg:text-2xl">{role.name}</h1>
          {role.longName && <p title={role.longName} className="line-clamp-2 text-sm [overflow-wrap:anywhere]">{role.longName}</p>}
          <p className="truncate text-[13px] text-mute">
            <span className={stateText(state)}>{STATE_NAMES[state]}</span>
            {[role.since !== null && lasting(role.since), role.machine, role.manager && `sous ${role.manager}`, role.helps && `aussi dans ${role.helps}`].filter(Boolean).map(one => ` · ${one}`)}
          </p>
        </div>
        {session?.hasScreen && <Button asChild className="px-3 lg:px-4"><Link to={`/ecran/${session.sid}`}>Écran</Link></Button>}
        {session?.link && <Button asChild variant="primary" className="px-3 lg:px-4"><a href={session.link} target="_blank" rel="noopener">Ouvrir<span className="hidden lg:inline"> dans Claude</span></a></Button>}
        <OpenButton key={role.name} role={role} variant="primary" />
      </div>
      <DoorSaid role={role} className="mt-2 max-w-[70ch]" />
      <nav aria-label={`Pages de ${role.name}`} className="mt-1 flex gap-5 overflow-x-auto text-sm font-semibold text-mute [scrollbar-width:none]">
        <Link to={talkLink(role.name)} replace aria-current={tab === 'talk' ? 'page' : undefined} className={TAB}>Conversation</Link>
        <Link to={roleLink(role.name)} replace aria-current={tab === 'tasks' ? 'page' : undefined} className={TAB}>Tâches</Link>
        {role.isKnown && (hasSuite() ? <Link to={`/equipe/${encodeURIComponent(role.name)}/fiche`} replace aria-current={tab === 'sheet' ? 'page' : undefined} className={TAB}>Fiche</Link>
          : <a href={at(`/role/${encodeURIComponent(role.name)}`)} className={TAB}>Fiche</a>)}
      </nav>
    </header>
  )
}
