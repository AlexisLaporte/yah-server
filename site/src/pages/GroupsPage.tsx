import { useEffect } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { type Project, useEntered, useTeam } from '@/api/queries'
import { GroupView } from '@/components/group/GroupView'
import { NewGroup } from '@/components/group/NewGroup'
import { Panes } from '@/components/Panes'
import { Pending, Shell } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { shownState } from '@/lib/roles'
import { tint } from '@/lib/tint'
import { at } from '@/lib/place'

const ROW = 'flex min-h-14 flex-col justify-center border-b border-hair px-4 py-2.5 hover:bg-card lg:aria-[current]:bg-card'

function Row({ group, isCurrent }: { group: Project; isCurrent: boolean }) {
  const asks = group.roles.reduce((sum, one) => sum + one.asks, 0), open = group.roles.filter(one => shownState(one) !== 'closed').length
  const facts = [group.tasks > 0 && `${group.tasks} tâche${group.tasks > 1 ? 's' : ''}`, group.roles.length ? `${open} agent${open > 1 ? 's' : ''} ouvert${open > 1 ? 's' : ''} sur ${group.roles.length}` : 'aucun agent'].filter(Boolean)
  return (
    <li><Link to={`/groupe/${encodeURIComponent(group.name)}`} aria-current={isCurrent ? 'true' : undefined} className={ROW}>
      <b className="wrap-anywhere" style={tint(group.color)}>{group.title}</b>
      <span className="text-[13px] text-mute">{asks > 0 && <><span className="font-semibold text-wait">{asks} pour toi</span> · </>}{facts.join(' · ')}</span>
    </Link></li>
  )
}

/** Ses groupes, ceux où une autre personne l'a fait entrer, et celui qu'on ouvre. */
export function GroupsPage() {
  const { data: team, error } = useTeam(), entered = useEntered(!!team?.hasAccount), name = useParams().group, navigate = useNavigate(), isNew = useSearchParams()[0].has('nouveau')
  const first = team?.projects[0]?.name, group = team?.projects.find(one => one.name === name)
  useEffect(() => { if (!name && !isNew && first && window.matchMedia('(min-width: 64rem)').matches) navigate(`/groupe/${encodeURIComponent(first)}`, { replace: true }) }, [name, isNew, first, navigate])
  if (!team) return <Shell><Pending error={error} /></Shell>
  return (
    <Shell current="/groupe">
      {!name && <title>Groupes · yah</title>}
      <Panes label="Groupes" isOpen={!!name || isNew} list={(
        <div className="min-h-0 flex-1 overflow-y-auto pb-6">
          <div className="flex min-h-11 items-center justify-between gap-3 border-b border-line px-4 pt-4 pb-3">
            <h2 className="text-2xl font-bold tracking-tight">Groupes</h2>
            <Button asChild><Link to="/groupe?nouveau=1">Nouveau</Link></Button>
          </div>
          <ul>{team.projects.map(one => <Row key={one.name} group={one} isCurrent={one.name === name} />)}</ul>
          {!team.projects.length && <p className="px-4 py-8 text-center text-mute">Aucun groupe pour l'instant.</p>}
          {entered.error && <p role="alert" className="px-4 py-3 text-sm text-fail">Les groupes où tu es entré n'ont pas pu être lus : {entered.error.message}</p>}
          {!!entered.data?.entered.length && (
            <>
              <h3 className="px-4 pt-5 pb-1 text-sm font-bold">Chez d'autres personnes</h3>
              <ul>{entered.data.entered.map(one => <li key={one.href}><a href={one.href} className={ROW}><b className="wrap-anywhere" style={tint(one.color)}>{one.group}</b><span className="text-[13px] text-mute">chez {one.owner}</span></a></li>)}</ul>
            </>
          )}
          {team.archivedProjects > 0 && <a href={at('/archives')} className="flex min-h-11 items-center px-4 pt-2 text-[13px] text-mute hover:underline">{team.archivedProjects} archivé{team.archivedProjects > 1 && 's'} ›</a>}
        </div>
      )}>
        {name ? <GroupView key={name} name={name} project={group} team={team} /> : isNew && <NewGroup />}
      </Panes>
    </Shell>
  )
}
