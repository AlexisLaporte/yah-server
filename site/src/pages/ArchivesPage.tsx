import { Link } from 'react-router'
import { useArchives } from '@/api/account'
import { Pending, Shell } from '@/components/Shell'
import { dayText } from '@/lib/todos'
import { dayOf } from '@/lib/time'

function Section({ title, none, lines }: { title: string; none: string; lines: { name: string; to: string; said: string }[] }) {
  return (
    <section aria-label={title}>
      <h2 className="border-b border-line pb-1.5 text-sm font-bold">{title} <span className="font-normal text-mute">{lines.length}</span></h2>
      {!lines.length && <p className="py-3 text-mute">{none}</p>}
      <ul>{lines.map(one => <li key={one.name}><Link to={one.to} className="flex min-h-13 flex-col justify-center border-b border-hair py-2 hover:bg-card"><b className="wrap-anywhere">{one.name}</b><span className="text-[13px] text-mute">{one.said}</span></Link></li>)}</ul>
    </section>
  )
}

/** Ce qui ne s'ouvre plus et ne reçoit plus rien ; on le rouvre depuis sa page. */
export function ArchivesPage() {
  const { data: found, error } = useArchives(), today = dayOf(new Date()), done = (one: { by: string; at: number }) => `archivé par ${one.by}, ${dayText(dayOf(new Date(one.at)), today)}`
  if (!found) return <Shell><Pending error={error} /></Shell>
  return (
    <Shell current={null}>
      <title>Archivés · yah</title>
      <div className="flex-1 overflow-y-auto px-4 py-4 lg:px-8">
        <div className="flex max-w-2xl flex-col gap-6">
          <div><h1 className="text-xl font-bold tracking-tight lg:text-2xl">Archivés</h1><p className="text-mute">Tout est gardé. Ouvre une ligne pour la rouvrir.</p></div>
          <Section title="Groupes" none="Aucun groupe archivé." lines={found.groups.map(one => ({ name: one.name, to: `/groupe/${encodeURIComponent(one.name)}`, said: `${one.agents} agent${one.agents > 1 ? 's' : ''}, ${done(one)}` }))} />
          <Section title="Agents des groupes actifs" none="Aucun." lines={found.agents.map(one => ({ name: one.name, to: `/equipe/${encodeURIComponent(one.name)}/fiche`, said: `${one.group === '_' ? 'Transverses' : one.group}, ${done(one)}` }))} />
        </div>
      </div>
    </Shell>
  )
}
