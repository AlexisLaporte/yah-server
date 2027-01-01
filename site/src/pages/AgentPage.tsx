import { Link, useParams } from 'react-router'
import { useAgent } from '@/api/agents'
import { useRole } from '@/api/queries'
import { RoleHead } from '@/components/RoleHead'
import { Pending, Shell } from '@/components/Shell'
import { SheetSettings } from '@/components/agent/SheetSettings'
import { SheetText } from '@/components/agent/SheetText'
import { AgentPanes } from '@/components/agent/AgentPanes'
import { cn } from '@/lib/cn'
import { hasSide } from '@/lib/place'

/** La fiche d'un agent et ses réglages. Archivé, il n'a plus que cette page. */
export function AgentPage() {
  const name = useParams().role!, { data: agent, error } = useAgent(name), page = useRole(name).data
  if (!agent) return <Shell><Pending error={error} /></Shell>
  return (
    <Shell>
      <title>{`Fiche de ${agent.name} · yah`}</title>
      <AgentPanes current={name}>
      {agent.isActive && page ? <RoleHead page={page} tab="sheet" /> : (
        <header className="shrink-0 border-b border-line px-4 py-3 lg:px-8">
          <Link to="/equipe" className="inline-flex min-h-9 items-center text-[13px] font-semibold text-mute hover:underline">‹ Agents</Link>
          <h1 className="text-xl font-bold tracking-tight wrap-anywhere lg:text-2xl">{agent.name}</h1>
          {!agent.isActive && <p className="text-sm text-mute">Archivé.</p>}
        </header>
      )}
      <div className="@container flex-1 overflow-y-auto px-4 pt-3 pb-8 lg:px-8">
        <div className={cn('grid max-w-6xl gap-x-12 gap-y-8', hasSide() ? '@4xl:grid-cols-[minmax(0,1fr)_22rem]' : 'lg:grid-cols-[minmax(0,1fr)_22rem]')}>
          <SheetText key={agent.name} agent={agent} />
          <div className="flex min-w-0 flex-col gap-7"><SheetSettings agent={agent} /></div>
        </div>
      </div>
      </AgentPanes>
    </Shell>
  )
}
