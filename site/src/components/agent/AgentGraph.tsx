import { type KeyboardEvent, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { useFlow } from '@/api/flow'
import { type Role, type State, type Team, useRole } from '@/api/queries'
import { Chip } from '@/components/Panes'
import { RoleHead } from '@/components/RoleHead'
import { RoleList } from '@/components/RoleList'
import { Dot } from '@/components/State'
import { between, type Flow, linksOf, ME, radiusOf, strongest, type Link as Exchange } from '@/lib/flow'
import { type Group, groupsOf, packed, type Point, unfolded } from '@/lib/graph'
import { shownState, STATE_NAMES } from '@/lib/roles'

const FILL: Record<State, string> = { waiting: 'var(--wait-dot)', working: 'var(--run)', idle: 'var(--idle-dot)', closed: 'var(--desk)' }
type Shown = 'all' | 'open' | 'waiting'
const PERIODS = [[1, '24 h'], [7, '7 jours'], [30, '30 jours']] as const
const thousands = (value: number) => value.toLocaleString('fr-FR')
const isStill = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

const press = (act: () => void) => ({ onClick: act, onKeyDown: (event: KeyboardEvent) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); act() } } })

/** Les tailles d'une période, figées à leur première lecture : les places en dépendent, elles ne bougent pas en direct. */
function useSizes(flow: Flow | undefined, days: number) {
  const [frozen, setFrozen] = useState<{ days: number; done: Map<string, number> } | null>(null)
  if (flow && flow.days === days && frozen?.days !== days) setFrozen({ days, done: new Map(flow.loads.map(one => [one.name, one.done])) })
  return useMemo(() => {
    const most = frozen ? Math.max(0, ...frozen.done.values()) : 0
    return (name: string) => radiusOf(frozen?.done.get(name) ?? 0, most)
  }, [frozen])
}

/** Un ruban d'un point à un autre, bombé d'un côté : l'aller et le retour ne se recouvrent pas. */
function bent(from: Point, to: Point, pullIn = 0, pullOut = 0, bend = 0.16) {
  const dx = to.x - from.x, dy = to.y - from.y, long = Math.hypot(dx, dy) || 1
  const start = { x: from.x + dx / long * pullOut, y: from.y + dy / long * pullOut }, end = { x: to.x - dx / long * pullIn, y: to.y - dy / long * pullIn }
  return `M${start.x},${start.y} Q${(from.x + to.x) / 2 - dy * bend},${(from.y + to.y) / 2 + dx * bend} ${end.x},${end.y}`
}

/** Les messages d'un lien : un ruban selon leur volume, et des points qui glissent dans leur sens. */
function Ribbon({ d, share, color, isStrong }: { d: string; share: number; color: string; isStrong?: boolean }) {
  const width = 1 + 11 * Math.sqrt(share), dots = isStill() ? 0 : 1 + Math.round(3 * share), lasts = 5 - 2 * share
  return (
    <g pointerEvents="none">
      <path d={d} fill="none" style={{ stroke: color }} strokeWidth={width} strokeLinecap="round" opacity={isStrong ? 0.42 : 0.2} />
      {Array.from({ length: dots }, (_, index) => (
        <circle key={index} r={1.8 + 1.4 * share} style={{ fill: color }}>
          <animateMotion dur={`${lasts}s`} begin={`${-index * lasts / dots}s`} repeatCount="indefinite" path={d} />
        </circle>
      ))}
    </g>
  )
}

/** Qui est sous qui, dans quel état, qui attend qui, et ce qui se fait et s'échange. La liste des agents en est l'équivalent écrit. */
export function AgentGraph({ team }: { team: Team }) {
  const groups = useMemo(() => groupsOf(team), [team])
  const [open, setOpen] = useState(''), [picked, setPicked] = useState(''), [shown, setShown] = useState<Shown>('all'), [only, setOnly] = useState('')
  const [hasWaits, setHasWaits] = useState(false), [isHidden, setIsHidden] = useState(false), [days, setDays] = useState(7)
  // Les noms masqués, le menu de côté tait aussi les siens (app.css).
  useEffect(() => {
    document.documentElement.toggleAttribute('data-anonymous', isHidden)
    return () => document.documentElement.removeAttribute('data-anonymous')
  }, [isHidden])
  const flow = useFlow(days).data, sizeOf = useSizes(flow, days)
  const whole = useMemo(() => packed(groups, sizeOf), [groups, sizeOf])
  const group = groups.find(one => one.title === open)
  const places = useMemo(() => (group ? unfolded(group) : whole.places), [group, whole])
  const everyone = groups.flatMap(one => one.roles.map(role => ({ role, group: one })))
  const roles = group ? everyone.filter(one => one.group === group) : everyone
  const chiefs = new Map(roles.filter(one => one.role.leads).map(one => [one.role.leads!, one.role.name]))
  const number = new Map(everyone.map((one, index) => [one.role.name, index + 1]))
  const groupByName = new Map(everyone.map(one => [one.role.name, one.group]))
  const nameOf = (name: string) => (name === ME ? 'toi' : isHidden ? `agent ${number.get(name) ?? '?'}` : name)
  const titleOf = (one: Group) => (isHidden ? `projet ${groups.indexOf(one) + 1}` : one.title)
  const loads = new Map(flow?.loads.map(one => [one.name, one]))
  const mostOpen = Math.max(1, ...(flow?.loads.map(one => one.open) ?? []))
  const links = useMemo(() => (flow ? linksOf(flow) : []), [flow])
  const spot = (name: string): Point | undefined => (name === ME && !group ? { x: 0, y: 0 } : places.get(name))

  // L'agent choisi montre tous ses liens ; sinon, les paires les plus fortes : entre groupes en vue d'ensemble, dedans quand l'un est déplié.
  const own = picked ? links.filter(one => one.from === picked || one.to === picked) : []
  const partners = new Set(own.flatMap(one => [one.from, one.to]))
  const strong = useMemo(() => strongest(links), [links])
  const centres = new Map<string, Point>([[ME, { x: 0, y: 0 }], ...whole.bubbles.map(one => [one.group.title, { x: one.x, y: one.y }] as [string, Point])])
  const radii = new Map<string, number>([[ME, 34], ...whole.bubbles.map(one => [one.group.title, one.r] as [string, number])])
  const wide = group ? [] : between(strong, name => (name === ME ? ME : groupByName.get(name)?.title ?? null))
  const near = strong.filter(one => spot(one.from) && spot(one.to) && (group || groupByName.get(one.from) === groupByName.get(one.to)))
  const drawn: Exchange[] = picked ? own.filter(one => spot(one.from) && spot(one.to)) : near
  const most = Math.max(1, ...drawn.map(one => one.messages)), mostWide = Math.max(1, ...wide.map(one => one.messages))
  const colorOf = (name: string) => groupByName.get(name)?.color ?? 'var(--ink)'

  const isLit = (role: Role, of: Group) => (!picked || partners.has(role.name) || role.name === picked)
    && (!only || of.title === only) && (shown === 'all' || (shown === 'open' ? shownState(role) !== 'closed' : shownState(role) === 'waiting'))
  const lit = new Set(roles.filter(one => isLit(one.role, one.group)).map(one => one.role.name))

  const xs = group ? [...places.values()].flatMap(one => [one.x - 40, one.x + 230]) : whole.bubbles.flatMap(one => [one.x - one.r, one.x + one.r])
  const ys = group ? [...places.values()].flatMap(one => [one.y - 40, one.y + 40]) : whole.bubbles.flatMap(one => [one.y - one.r - 4, one.y + one.r + 44])
  const box = { x: Math.min(...xs) - 16, y: Math.min(...ys) - 16, w: Math.max(...xs) - Math.min(...xs) + 32, h: Math.max(...ys) - Math.min(...ys) + 32 }
  const link = (from: Point, to: Point) => (group ? `M${from.x},${from.y} C${(from.x + to.x) / 2},${from.y} ${(from.x + to.x) / 2},${to.y} ${to.x},${to.y}` : `M${from.x},${from.y} L${to.x},${to.y}`)

  const figures = flow && [
    [flow.loads.reduce((sum, one) => sum + one.done, 0), 'tâches finies'], [flow.loads.reduce((sum, one) => sum + one.open, 0), 'tâches ouvertes'],
    [flow.exchanges.reduce((sum, one) => sum + one.messages, 0), 'messages échangés'],
  ] as const

  return (
    <div className="flex min-h-0 flex-1 dark:bg-[#06090f]">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2 px-5 pt-4 pb-1">
          <h1 className="mr-2 text-2xl font-bold tracking-tight">Agents</h1>
          {group && <button type="button" onClick={() => setOpen('')} className="min-h-9 text-sm font-semibold hover:underline">‹ Tous les groupes</button>}
          <div role="group" aria-label="Agents à montrer" className="flex gap-1.5">
            {([['all', 'Tous'], ['open', 'Ouverts'], ['waiting', "T'attendent"]] as const).map(([id, said]) => <Chip key={id} isOn={shown === id} onClick={() => setShown(id)}>{said}</Chip>)}
          </div>
          <Chip isOn={hasWaits} onClick={() => setHasWaits(!hasWaits)}>Qui attend qui</Chip>
          <Chip isOn={isHidden} onClick={() => setIsHidden(!isHidden)}>Masquer les noms</Chip>
          {!group && !isHidden && (
            <select value={only} onChange={event => setOnly(event.target.value)} aria-label="Groupe" className="min-h-9 rounded-full border border-line bg-desk px-3 text-sm">
              <option value="">Tous les groupes</option>{groups.map(one => <option key={one.key}>{one.title}</option>)}
            </select>
          )}
          <span className="flex-1" />
          <Link to="/equipe" className="min-h-9 content-center text-sm font-semibold hover:underline">Liste ›</Link>
        </div>
        <div className="flex flex-wrap items-end justify-between gap-3 px-5 pb-1">
          <dl className="flex gap-8">
            {figures?.map(([value, said]) => <div key={said} className="flex flex-col-reverse"><dt className="text-[13px] text-mute">{said}</dt><dd className="text-3xl font-extrabold tracking-tight">{thousands(value)}</dd></div>)}
          </dl>
          <div role="group" aria-label="Période" className="flex gap-1.5">{PERIODS.map(([value, said]) => <Chip key={value} isOn={days === value} onClick={() => setDays(value)}>{said}</Chip>)}</div>
        </div>
        <div className="min-h-0 flex-1 overflow-auto">
          <svg role="group" aria-label={group ? `Graphe de ${titleOf(group)}` : 'Graphe des agents'} viewBox={`${box.x} ${box.y} ${box.w} ${box.h}`} preserveAspectRatio={group ? 'xMinYMin meet' : 'xMidYMid meet'}
            className={group ? 'block' : 'block size-full'} width={group ? box.w : undefined} height={group ? box.h : undefined}>
            <defs>
              <marker id="waits" viewBox="0 0 8 8" refX="6" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="var(--fail)" /></marker>
              {groups.map((one, index) => (
                <radialGradient key={one.key} id={`halo-${index}`}>
                  <stop offset="0" style={{ stopColor: one.color }} stopOpacity=".22" /><stop offset=".68" style={{ stopColor: one.color }} stopOpacity=".10" /><stop offset="1" style={{ stopColor: one.color }} stopOpacity="0" />
                </radialGradient>
              ))}
            </defs>
            {!group && whole.bubbles.map(one => <path key={one.group.key} d={`M0,0 L${one.x},${one.y}`} style={{ stroke: one.group.color }} strokeWidth="1.5" opacity=".22" />)}
            {!group && whole.bubbles.map(one => (
              <g key={one.group.key} opacity={only && only !== one.group.title ? 0.2 : 1}>
                <circle cx={one.x} cy={one.y} r={one.r * 1.22} fill={`url(#halo-${groups.indexOf(one.group)})`} pointerEvents="none" />
                <circle cx={one.x} cy={one.y} r={one.r} fill="transparent" style={{ stroke: one.group.color }} strokeOpacity=".28" strokeWidth="1"
                  role="button" tabIndex={0} aria-label={`Déplier ${titleOf(one.group)}`} className="cursor-pointer" {...press(() => setOpen(one.group.title))} />
              </g>
            ))}
            {!picked && !only && wide.map(one => {
              const from = centres.get(one.from), to = centres.get(one.to)
              return from && to && <Ribbon key={`${one.from}>${one.to}`} d={bent(from, to, radii.get(one.to)! * 0.8, radii.get(one.from)! * 0.8)} share={one.messages / mostWide} color={groups.find(it => it.title === one.from)?.color ?? 'var(--ink)'} />
            })}
            {roles.map(({ role, group: of }) => {
              const from = role.manager ? places.get(role.manager) : undefined, to = places.get(role.name)!
              return from && <path key={role.name} d={link(from, to)} fill="none" style={{ stroke: of.color }} strokeWidth="1.2" opacity={lit.has(role.name) ? 0.45 : 0.07} />
            })}
            {roles.map(({ role, group: of }) => {
              const chief = role.helps ? chiefs.get(role.helps) : undefined, from = chief ? places.get(chief) : undefined
              return from && <path key={role.name} d={link(from, places.get(role.name)!)} fill="none" style={{ stroke: of.color }} strokeWidth="1.1" strokeDasharray="4 4" opacity={lit.has(role.name) ? 0.4 : 0.06} />
            })}
            {(!only || picked) && drawn.map(one => (
              <Ribbon key={`${one.from}>${one.to}`} isStrong={!!picked} d={bent(spot(one.from)!, spot(one.to)!)} share={one.messages / most} color={colorOf(one.from)} />
            ))}
            {hasWaits && roles.flatMap(({ role }) => role.waitsOn.filter(name => places.has(name) && name !== role.name).map(name => (
              <path key={`${role.name}>${name}`} d={bent(places.get(role.name)!, places.get(name)!, sizeOf(name) + 3, 0, 0.18)} fill="none" stroke="var(--fail)" strokeWidth="1.4" markerEnd="url(#waits)" opacity={lit.has(role.name) ? 0.85 : 0.08} />
            )))}
            {!group && (<g aria-hidden><circle r="44" fill="var(--ink)" opacity=".1" /><circle r="30" fill="var(--ink)" /><text y="5" textAnchor="middle" fontSize="15" fontWeight="700" fill="var(--desk)">toi</text></g>)}
            {roles.map(({ role }) => {
              const at = places.get(role.name)!, state = shownState(role), load = loads.get(role.name), r = sizeOf(role.name)
              const said = `${nameOf(role.name)}, ${STATE_NAMES[state]}${load ? `, ${load.done} finies, ${load.open} ouvertes` : ''}`
              return (
                <g key={role.name} transform={`translate(${at.x},${at.y})`} opacity={lit.has(role.name) ? 1 : 0.13} role="button" tabIndex={0} aria-pressed={picked === role.name}
                  aria-label={said} className="cursor-pointer" onMouseDown={event => event.preventDefault()} {...press(() => setPicked(picked === role.name ? '' : role.name))}>
                  <title>{said}</title>
                  {state !== 'closed' && <circle r={r + (state === 'waiting' ? 8 : 5)} style={{ fill: FILL[state] }} opacity={state === 'waiting' ? 0.3 : 0.14} />}
                  {!!load?.open && <circle r={r + 3.5} fill="none" stroke="var(--ink)" strokeOpacity=".4" strokeWidth={0.8 + 4 * Math.sqrt(load.open / mostOpen)} />}
                  <circle r={r} style={{ fill: FILL[state], stroke: picked === role.name ? 'var(--ink)' : state === 'closed' ? 'var(--idle-dot)' : 'var(--desk)' }} strokeWidth={picked === role.name ? 3 : 1.5} />
                  {group && <text x={r + 8} y="5" fontSize="13" fontWeight={role.leads ? 700 : 500} style={{ fill: 'var(--ink)', stroke: 'var(--desk)' }} strokeWidth="4" paintOrder="stroke">{nameOf(role.name)}</text>}
                </g>
              )
            })}
            {!group && whole.bubbles.map(one => (
                <g key={one.group.key} role="presentation" opacity={only && only !== one.group.title ? 0.2 : 1} className="cursor-pointer" onClick={() => setOpen(one.group.title)}>
                  <text paintOrder="stroke" stroke="var(--desk)" strokeWidth="5" x={one.x} y={one.y + one.r + 19} textAnchor="middle" fontSize="18" fontWeight="700" style={{ fill: one.group.color }}>{titleOf(one.group)}</text>
                  <text paintOrder="stroke" stroke="var(--desk)" strokeWidth="5" x={one.x} y={one.y + one.r + 36} textAnchor="middle" fontSize="12" style={{ fill: 'var(--mute)' }}>{countsOf(one.group.roles)}</text>
                </g>
            ))}
          </svg>
        </div>
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-2 text-[13px] text-mute">
          {(['waiting', 'working', 'idle', 'closed'] as const).map(state => <span key={state} className="flex items-center gap-1.5"><Dot state={state} />{STATE_NAMES[state]}</span>)}
          <span>taille : tâches finies</span><span>anneau : tâches ouvertes</span><span>épaisseur et points : messages, dans leur sens</span><span>— son chef</span><span>┄ sa seconde équipe</span>
        </p>
      </div>
      {picked && <Picked name={picked} said={nameOf(picked)} isHidden={isHidden} load={loads.get(picked)} own={own} nameOf={nameOf} onPick={setPicked} onClose={() => setPicked('')} />}
    </div>
  )
}

function countsOf(roles: Role[]): string {
  const waiting = roles.filter(one => shownState(one) === 'waiting').length, working = roles.filter(one => shownState(one) === 'working').length
  return [`${roles.length} agent${roles.length > 1 ? 's' : ''}`, working && `${working} au travail`, waiting && `${waiting} t'attend${waiting > 1 ? 'ent' : ''}`].filter(Boolean).join(' · ')
}

type Given = { name: string; said: string; isHidden: boolean; load?: { open: number; done: number }; own: Exchange[]; nameOf: (name: string) => string; onPick: (name: string) => void; onClose: () => void }

/** L'agent choisi, à côté du graphe : ses tâches, avec qui il parle le plus. Les noms masqués, rien qui le nomme. */
function Picked({ name, said, isHidden, load, own, nameOf, onPick, onClose }: Given) {
  const page = useRole(name).data
  const top = (links: Exchange[], side: 'from' | 'to') => [...links].sort((a, b) => b.messages - a.messages).slice(0, 5).map(one => (
    <li key={one[side]}>
      <button type="button" disabled={one[side] === ME} onClick={() => onPick(one[side])} className="flex min-h-9 w-full items-center justify-between gap-3 border-b border-hair text-left enabled:hover:bg-card">
        <span className="truncate">{nameOf(one[side])}</span><span className="shrink-0 text-[13px] text-mute">{thousands(one.messages)}</span>
      </button>
    </li>
  ))
  const sent = own.filter(one => one.from === name), got = own.filter(one => one.to === name)
  return (
    <aside aria-label={said} className="flex w-[23rem] shrink-0 flex-col overflow-y-auto border-l border-line bg-desk">
      <button type="button" onClick={onClose} className="min-h-11 self-end px-4 text-sm font-semibold text-mute hover:text-ink">Fermer ✕</button>
      {isHidden ? <h2 className="px-5 text-2xl font-bold">{said}</h2> : page && <RoleHead page={page} tab="tasks" />}
      <div className="flex flex-col gap-4 px-5 py-4">
        {load && <p><b>{thousands(load.done)}</b> tâches finies · <b>{thousands(load.open)}</b> ouvertes</p>}
        {!isHidden && page?.role.current && <div><h3 className="text-sm font-bold">En cours</h3><p>{page.role.current.subject}</p></div>}
        {sent.length > 0 && <div><h3 className="text-sm font-bold">Écrit le plus à</h3><ul>{top(sent, 'to')}</ul></div>}
        {got.length > 0 && <div><h3 className="text-sm font-bold">Reçoit le plus de</h3><ul>{top(got, 'from')}</ul></div>}
        {!own.length && <p className="text-mute">Aucun message sur la période.</p>}
      </div>
    </aside>
  )
}

/** La vue « Graphe » : au téléphone, l'arbre en liste, pas un dessin à pincer. */
export const GraphView = ({ team }: { team: Team }) => (
  <>
    <div className="hidden min-h-0 flex-1 lg:flex"><AgentGraph team={team} /></div>
    <div className="flex-1 overflow-y-auto px-4 py-4 lg:hidden"><h1 className="mb-3 text-2xl font-bold">Agents</h1><RoleList team={team} /></div>
  </>
)
