import { Link } from 'react-router'
import type { RolePage } from '@/api/queries'
import { initials, roleLink, STATE_NAMES, stateOf, talkLink } from '@/lib/roles'
import { lasting } from '@/lib/time'
import { Badge, stateText } from './State'
import { Button } from './ui/button'

const TAB = 'flex min-h-11 items-center border-b-2 border-transparent whitespace-nowrap aria-[current]:border-primary aria-[current]:text-ink'

/** Le haut des pages d'un rôle : qui il est, son état, et ses onglets. */
export function RoleHead({ page, tab }: { page: RolePage; tab: 'overview' | 'talk' }) {
  const { role, project } = page, session = role.sessions[0], state = stateOf(role)
  return (
    <header className="shrink-0 border-b border-line px-4 pt-2 lg:px-8 lg:pt-4">
      <p className="text-[13px] text-mute">
        <Link to="/equipe" className="inline-flex min-h-9 items-center font-semibold hover:underline">‹ Équipe</Link>
        {project && project !== '_' && <> · <a href={`/projet/${encodeURIComponent(project)}`} className="hover:underline">{project}</a></>}
      </p>
      <div className="flex items-center gap-3">
        <Badge state={state}>{initials(role.name)}</Badge>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-xl font-bold tracking-tight lg:text-2xl">{role.name}</h1>
          <p className="truncate text-[13px] text-mute">
            <span className={stateText(state)}>{STATE_NAMES[state]}</span>
            {[role.since !== null && lasting(role.since), role.machine, role.manager && `sous ${role.manager}`].filter(Boolean).map(one => ` · ${one}`)}
          </p>
        </div>
        {session?.hasScreen && <Button asChild className="px-3 lg:px-4"><Link to={`/ecran/${session.sid}`}>Écran</Link></Button>}
        {session?.link && <Button asChild variant="primary" className="px-3 lg:px-4"><a href={session.link} target="_blank" rel="noopener">Ouvrir<span className="hidden lg:inline"> dans Claude</span></a></Button>}
      </div>
      <nav aria-label={`Pages de ${role.name}`} className="mt-1 flex gap-5 overflow-x-auto text-sm font-semibold text-mute [scrollbar-width:none]">
        <Link to={roleLink(role.name)} replace aria-current={tab === 'overview' ? 'page' : undefined} className={TAB}>Vue d'ensemble</Link>
        <Link to={talkLink(role.name)} replace aria-current={tab === 'talk' ? 'page' : undefined} className={TAB}>Conversation</Link>
        {role.isKnown && <a href={`/role/${encodeURIComponent(role.name)}`} className={TAB}>Fiche et réglages</a>}
      </nav>
    </header>
  )
}
