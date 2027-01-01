import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { useAccount } from '@/api/account'
import { type GuestGroup, type GuestTask, useGuestAsk, useGuestGroup, useLoneTask } from '@/api/guest'
import { GuestTaskCard } from '@/components/guest/GuestTaskCard'
import { Chip, FIELD } from '@/components/Panes'
import { Prose } from '@/components/Prose'
import { Refused } from '@/components/Refused'
import { Frame, Pending } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { at } from '@/lib/place'
import { tint } from '@/lib/tint'

/** Le cadre d'une personne invitée : ses groupes et son compte, sans le menu d'un espace. Qui a le sien y revient par « yah ». */
function Guest({ children, title }: { children: React.ReactNode; title: string }) {
  const account = useAccount().data
  return (
    <Frame current={null} count={0} name={account?.name} hasAccount isGuest={!account?.hasSpace}>
      <title>{`${title} · yah`}</title>
      <div className="flex-1 overflow-y-auto"><div className="mx-auto flex w-full max-w-[720px] flex-col gap-5 px-4 py-4 lg:px-6">
        <a href={at('/groupes')} className="-my-2 flex min-h-11 items-center self-start text-sm font-semibold text-mute">‹ Groupes</a>
        {children}
      </div></div>
    </Frame>
  )
}

const Heading = ({ title, count }: { title: string; count: number }) => <h2 className="border-b border-line pb-1.5 text-sm font-bold">{title} <span className="font-normal text-mute">{count}</span></h2>

function Asking({ found }: { found: GuestGroup }) {
  const ask = useGuestAsk(found.account, found.group), [isOpen, setIsOpen] = useState(false), [title, setTitle] = useState(''), [text, setText] = useState(''), [to, setTo] = useState('')
  if (!isOpen) return <Button variant="primary" className="self-start" onClick={() => setIsOpen(true)}>Demander quelque chose</Button>
  return (
    <form aria-label="Demander quelque chose" className="flex flex-col gap-3 rounded-2xl border border-line p-4"
      onSubmit={event => { event.preventDefault(); ask.mutate({ title: title.trim(), text, to: to || null }, { onSuccess: () => { setTitle(''); setText(''); setIsOpen(false) } }) }}>
      <label className="flex flex-col gap-1 text-[13px] font-semibold">Quoi, en une ligne<input autoFocus required maxLength={120} value={title} onChange={event => setTitle(event.target.value)} className={`${FIELD} font-normal`} /></label>
      <label className="flex flex-col gap-1 text-[13px] font-semibold">Le détail, si besoin<textarea rows={3} value={text} onChange={event => setText(event.target.value)} className={`${FIELD} font-normal`} /></label>
      <label className="flex flex-col gap-1 text-[13px] font-semibold">À qui
        <select value={to} onChange={event => setTo(event.target.value)} className={`${FIELD} font-normal`}><option value="">{found.owner}</option>{found.agents.map(one => <option key={one.name} value={one.name}>{one.name}, agent</option>)}</select>
      </label>
      <p className="text-[13px] text-mute">Ce que tu demandes à un agent passe d'abord par {found.owner}, qui le lui confie ou non.</p>
      <div className="flex flex-wrap gap-2"><Button type="submit" variant="primary" disabled={ask.isPending || !title.trim()}>Demander</Button><Button variant="ghost" onClick={() => setIsOpen(false)}>Annuler</Button></div>
      <Refused error={ask.error} />
    </form>
  )
}

function Tasks({ found }: { found: GuestGroup }) {
  const open = found.tasks.filter(one => one.status === 'ouverte'), mine = open.filter(one => one.isMine), shared = open.filter(one => one.isShared && !one.isMine)
  const others = open.filter(one => !one.isMine && !shared.includes(one))
  // Ouvertes ou refermées de sa main : une tâche qui change de rubrique après un geste reste dépliée. Seule à l'attendre, une tâche l'est d'entrée.
  const [shown, setShown] = useState<Record<number, boolean>>(() => (mine.length === 1 ? { [mine[0]!.id]: true } : {}))
  // Titres et tâches sont frères : une tâche qui change de rubrique (un agent rend le tour) garde ce qu'elle y tapait.
  const block = (title: string, rows: GuestTask[], empty?: string) => (rows.length > 0 || empty) && [
    <div key={title} className="-mb-5 pt-2"><Heading title={title} count={rows.length} />{!rows.length && <p className="pt-2 pb-5 text-mute">{empty}</p>}</div>,
    ...rows.map(one => <GuestTaskCard key={one.id} task={one} account={found.account} owner={found.owner} group={found.group} isShown={!!shown[one.id]} onToggle={() => setShown(now => ({ ...now, [one.id]: !now[one.id] }))} />),
  ]
  return (
    <div className="flex flex-col gap-5">
      {[
        !found.canWrite && <p key="observes" className="text-mute">Tu observes ce groupe : tu le lis, sans y écrire ni y recevoir de tâche.</p>,
        found.canWrite && block('À toi', mine, "Rien ne t'attend dans ce groupe."),
        found.canWrite && <Asking key="asking" found={found} />,
        block('À deux, un agent y travaille', shared),
        block('Tes demandes', others.filter(one => one.isAsked)),
        block('Le groupe', others.filter(one => !one.isAsked)),
        block('Terminées', found.tasks.filter(one => one.status !== 'ouverte')),
      ].flat()}
    </div>
  )
}

const Member = ({ name, note }: { name: string; note?: string }) => <li className="flex min-h-12 flex-wrap items-center justify-between gap-3 border-b border-hair"><b className="wrap-anywhere">{name}</b>{note && <span className="text-[13px] text-mute">{note}</span>}</li>
const openSaid = (count: number) => `${count || 'aucune'} tâche${count > 1 ? 's' : ''} ouverte${count > 1 ? 's' : ''}`

function Group({ found }: { found: GuestGroup }) {
  const [view, setView] = useState<'taches' | 'equipe' | 'but'>('taches')
  const doing = found.current?.split('\n').map(line => line.replace(/^[#>*\-\s]+/, '').trim()).find(Boolean)
  const mine = found.tasks.filter(one => one.status === 'ouverte' && one.isMine).length
  return (
    <>
      <header className="flex flex-col gap-1">
        <h1 className="text-xl font-bold tracking-tight wrap-anywhere lg:text-2xl" style={tint(found.color)}>{found.group}</h1>
        <p className="text-mute">Chez {found.owner}</p>
        {doing && <p className="wrap-anywhere"><b>En ce moment :</b> {doing}</p>}
      </header>
      <nav aria-label="Vues du groupe" className="flex flex-wrap gap-2">
        {([['taches', 'Tâches'], ['equipe', 'Équipe'], ['but', 'But']] as const).map(([key, said]) => <Chip key={key} isOn={view === key} onClick={() => setView(key)}>{said}</Chip>)}
      </nav>
      {view === 'taches' && <Tasks found={found} />}
      {view === 'equipe' && (
        <ul><Member name={found.owner} />{found.canWrite && <Member name="Toi" note={openSaid(mine)} />}{found.agents.map(one => <Member key={one.name} name={one.name} note={`agent · ${openSaid(one.open)}`} />)}</ul>
      )}
      {view === 'but' && (
        <>
          {found.brief && <section aria-label="But et règles donnés aux agents"><Heading title="But et règles donnés aux agents" count={1} /><Prose text={found.brief} /></section>}
          {found.current && <section aria-label="Où en est le groupe"><Heading title="Où en est le groupe" count={1} /><Prose text={found.current} /></section>}
          {!found.brief && !found.current && <p className="text-mute">Rien n'est encore écrit.</p>}
        </>
      )}
    </>
  )
}

/** Un groupe où une autre personne l'a fait entrer. */
export function GuestGroupPage() {
  const [params] = useSearchParams(), account = Number(params.get('c')), group = params.get('g') ?? ''
  const { data: found, error } = useGuestGroup(account, group)
  return <Guest title={found?.group ?? 'Groupe'}>{found ? <Group key={`${account}:${group}`} found={found} /> : <Pending error={error} />}</Guest>
}

/** Une seule tâche, pour une personne qui n'est pas du groupe. */
export function GuestTaskPage() {
  const [params] = useSearchParams(), account = Number(params.get('c')), id = Number(params.get('n'))
  const { data: found, error } = useLoneTask(account, id)
  return (
    <Guest title={found?.task.title ?? 'Tâche'}>
      {!found ? <Pending error={error} /> : (
        <>
          <header className="flex flex-col gap-1">
            <h1 className="text-xl font-bold tracking-tight lg:text-2xl">Une tâche de {found.owner}</h1>
            <p className="text-mute">{found.owner} t'a ouvert cette tâche, et elle seule. Tu lis la demande et ce qui s'y écrit depuis ; ce que tu y écris se lit de {found.owner}, de ses agents et des personnes qui la suivent.</p>
          </header>
          <GuestTaskCard task={found.task} account={account} owner={found.owner} group={null} isShown />
        </>
      )}
    </Guest>
  )
}
