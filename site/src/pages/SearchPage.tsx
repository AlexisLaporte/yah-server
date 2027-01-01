import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useDeferredValue, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { get } from '@/api/client'
import type { components } from '@/api/schema'
import { Pending, Shell } from '@/components/Shell'
import { TaskRow } from '@/components/task/TaskRow'
import { at, PLACE } from '@/lib/place'
import { groupSaid } from '@/lib/tasks'
import { dayOf } from '@/lib/time'

type Found = components['schemas']['Found']
type Text = Found['texts'][number]

const Part = ({ title, children }: { title: string; children: ReactNode }) => <section aria-label={title}><h2 className="border-b border-line pb-1.5 text-sm font-bold">{title}</h2><ul>{children}</ul></section>
const Row = ({ children }: { children: ReactNode }) => <li className="border-b border-hair">{children}</li>
const ROW = 'flex min-h-14 flex-col justify-center py-2 wrap-anywhere hover:bg-card'
const KINDS = { brief: 'But et règles', chantier: 'En ce moment', role: 'Fiche' }

/** Un texte s'ouvre où il se lit : la fiche d'un agent, ou le groupe. Ceux des agents transverses n'ont pas de groupe dans l'application. */
function TextRow({ one }: { one: Text }) {
  const said = <><b>{one.kind === 'role' ? one.name : groupSaid(one.group)}</b><span className="text-[13px] text-mute">{KINDS[one.kind]}{one.excerpt && ` · ${one.excerpt}`}</span></>
  if (one.kind === 'role') return <Row><Link to={`/equipe/${encodeURIComponent(one.name)}/fiche`} className={ROW}>{said}</Link></Row>
  if (one.group !== '_') return <Row><Link to={`/groupe/${encodeURIComponent(one.group)}?voir=but`} className={ROW}>{said}</Link></Row>
  return <Row>{PLACE ? <span className={ROW}>{said}</span> : <a href={at(`/edit/_/${one.kind}`)} className={ROW}>{said}</a>}</Row>
}

function Results({ found, q }: { found: Found; q: string }) {
  const today = dayOf(new Date()), all = (which: string) => `/taches?${new URLSearchParams({ ...(which && { voir: which }), q })}`
  const tasks = (title: string, held: Found['open'], hasMore: boolean, which: string) => held.length > 0 && (
    <Part title={title}>
      {held.map(one => <TaskRow key={one.id} task={one} to={`/taches/${one.id}${which && `?voir=${which}`}`} today={today} />)}
      {hasMore && <li><Link to={all(which)} className="flex min-h-11 items-center text-sm font-semibold hover:underline">Toutes les voir ›</Link></li>}
    </Part>
  )
  if (![found.open, found.closed, found.agents, found.groups, found.texts].some(one => one.length)) return <p className="py-6 text-center text-mute">Rien ne correspond.</p>
  return (
    <>
      {tasks('Tâches en cours', found.open, found.hasMoreOpen, '')}
      {found.agents.length > 0 && <Part title="Agents">{found.agents.map(one => (
        <Row key={one.name}><Link to={`/equipe/${encodeURIComponent(one.name)}`} className={ROW}><b>{one.name}</b><span className="text-[13px] text-mute">{[one.longName, groupSaid(one.group), !one.isActive && 'archivé'].filter(Boolean).join(' · ')}</span></Link></Row>
      ))}</Part>}
      {found.groups.length > 0 && <Part title="Groupes">{found.groups.map(one => <Row key={one}><Link to={`/groupe/${encodeURIComponent(one)}`} className={ROW}><b>{one}</b></Link></Row>)}</Part>}
      {found.texts.length > 0 && <Part title="Textes">{found.texts.map(one => <TextRow key={`${one.group}/${one.kind}/${one.name}`} one={one} />)}</Part>}
      {tasks('Fini', found.closed, found.hasMoreClosed, 'finies')}
    </>
  )
}

/** Chercher partout : tâches, agents, groupes et textes. */
export function SearchPage() {
  const [params, setParams] = useSearchParams(), asked = params.get('q') ?? '', [q, setQ] = useState(asked), wanted = useDeferredValue(asked)
  const found = useQuery({ queryKey: ['search', wanted], enabled: !!wanted, placeholderData: before => before, queryFn: () => get<Found>(`/api/search?${new URLSearchParams({ q: wanted })}`) })
  // La recherche part quand elle cesse de taper.
  useEffect(() => {
    const timer = setTimeout(() => { if (q.trim() !== asked) setParams(q.trim() ? { q: q.trim() } : {}, { replace: true }) }, 250)
    return () => clearTimeout(timer)
  })
  return (
    <Shell current={null}>
      <title>Chercher · yah</title>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-8 lg:px-7 lg:pt-5">
        <div className="mx-auto flex max-w-3xl flex-col gap-5">
          <h1 className="sr-only">Chercher</h1>
          <input type="search" value={q} onChange={event => setQ(event.target.value)} maxLength={200} autoFocus={!asked} aria-label="Chercher partout" placeholder="Un mot, un agent, un numéro" className="mt-4 min-h-11 rounded-full border border-line bg-desk px-4 text-base" />
          {!asked && !PLACE && (
            <Part title="Textes des agents transverses">
              {(['brief', 'chantier'] as const).map(kind => <Row key={kind}><a href={at(`/edit/_/${kind}`)} className={ROW}><b>{KINDS[kind]}</b></a></Row>)}
            </Part>
          )}
          {asked && (found.data ? <Results found={found.data} q={asked} /> : <Pending error={found.error} />)}
        </div>
      </div>
    </Shell>
  )
}
