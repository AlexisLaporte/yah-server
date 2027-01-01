import { useEffect } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { agentLink, AgentPanes, firstAgent } from '@/components/agent/AgentPanes'
import { awaitedOf, useEntered, useTeam } from '@/api/queries'
import { Awaited } from '@/components/Awaited'
import { EnteredGroups } from '@/components/EnteredGroups'
import { GroupCard } from '@/components/GroupCard'
import { RoleList } from '@/components/RoleList'
import { Pending, Shell } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import { Link } from 'react-router'
import { at, hasGraph, hasScreens, hasSide } from '@/lib/place'
import { GraphView } from '@/components/agent/AgentGraph'
import { Around } from './Overview'

/** Ses groupes, une carte chacun ; et tous ses agents, avec leur état et leur organigramme (`?vue=agents`). */
export function TeamPage() {
  const { data: team, error } = useTeam(), entered = useEntered(!!team?.hasAccount), [params, setParams] = useSearchParams()
  // Sur un grand écran, un agent s'ouvre de lui-même à côté de la liste.
  const navigate = useNavigate(), isGraph = hasGraph() && params.get('vue') === 'graphe', first = hasSide() && team && !isGraph ? firstAgent(team) : undefined, firstLink = first && agentLink(first)
  useEffect(() => { if (firstLink && window.matchMedia('(min-width: 64rem)').matches) navigate(firstLink, { replace: true }) }, [firstLink, navigate])
  if (!team) return <Shell><Pending error={error} /></Shell>
  const isEmpty = !team.projects.length && !team.strays.length && !team.alone.length && !team.machines.length
  const awaited = awaitedOf(entered.data)
  const isAgents = hasScreens() || params.get('vue') === 'agents'
  // Avec les nouveaux écrans, les groupes ont leur page : celle-ci est aux agents.
  const place = hasScreens() ? 'Agents' : 'Groupes'
  const view = (said: string, isShown: boolean, given: Record<string, string>) => (
    <button type="button" aria-pressed={isShown} onClick={() => setParams(given, { replace: true })} className={cn('min-h-11 rounded-full px-4 text-sm font-semibold text-mute', isShown && 'bg-card text-ink')}>{said}</button>
  )
  if (isGraph) return <Shell><title>Graphe des agents · yah</title><GraphView team={team} /></Shell>
  if (first) return (
    <Shell>
      <title>Agents · yah</title>
      <AgentPanes><p className="m-auto p-8 text-mute">Choisis un agent à gauche.</p></AgentPanes>
    </Shell>
  )
  return (
    <Shell>
      <title>{`${place} · yah`}</title>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-[86rem] flex-col gap-6 px-4 pt-4 pb-8 lg:px-8 lg:pt-6">
          <div className="flex flex-wrap items-center justify-between gap-x-6">
            <h1 className="text-[26px] font-bold tracking-tight">{place}</h1>
            {!isEmpty && !hasScreens() && <span className="flex flex-wrap gap-x-5 text-sm font-semibold">
              <a href={at('/taches')} className="flex min-h-11 items-center hover:underline">Toutes les tâches ›</a>
              {entered.data?.isOpen && <a href={at('/groupes')} className="flex min-h-11 items-center hover:underline">Personnes ›</a>}
              {team.hasAccount && <a href={at('/projets')} className="flex min-h-11 items-center hover:underline">Groupes partagés ›</a>}
            </span>}
          </div>
          {!hasScreens() && <EnteredGroups found={entered} />}
          {isEmpty && !entered.isLoading && !entered.error && !entered.data?.entered.length && (awaited.length > 0 ? <Awaited names={awaited} /> : <div><p className="mb-4 text-mute">Tu n'as pas encore de groupe avec des agents. Entre un code reçu, ou crée un groupe.</p><Button asChild variant="primary"><a href={at('/a-faire')}>Commencer</a></Button></div>)}
          {!isEmpty && !hasScreens() && <div role="group" aria-label="Ce qui se montre" className="-ml-1 flex gap-1">{view('Groupes', !isAgents, {})}{view('Tous les agents', isAgents, { vue: 'agents' })}</div>}
          {!isEmpty && !isAgents && (
            <>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{team.projects.map(it => <GroupCard key={it.name} group={it} />)}</div>
              <div className="flex flex-wrap gap-2">
                <Button asChild>{hasScreens() ? <Link to="/groupe?nouveau=1">Créer un groupe</Link> : <a href={at('/projets/nouveau')}>Créer un groupe</a>}</Button>
                {team.archivedProjects > 0 && <Button asChild variant="ghost"><a href={at('/archives')}>Groupes archivés · {team.archivedProjects}</a></Button>}
              </div>
            </>
          )}
          {!isEmpty && isAgents && <><RoleList team={team} /><div className="flex max-w-3xl flex-col gap-7 pt-4"><Around team={team} /></div></>}
        </div>
      </div>
    </Shell>
  )
}
