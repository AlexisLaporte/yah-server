import { type ReactNode, useState } from 'react'
import { useIsHome, useMembers, useMembersAct } from '@/api/members'
import { useTeam } from '@/api/queries'
import { FIELD } from '@/components/Panes'
import { LastAccess } from '@/components/LastAccess'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { everyRole } from '@/lib/roles'
import { type Gesture, nameOf, PERSON, type WholeTask } from '@/lib/tasks'
import { dayText } from '@/lib/todos'
import type { Act } from './TaskAct'

type Given = { task: WholeTask; act: Act; onDone: () => void }
const COLUMNS = { now: 'Maintenant', dated: 'À une date', later: 'Plus tard' } as const
const PRIORITIES = { '': 'Normale', P1: 'Urgente', P2: 'Haute', P3: 'Basse' } as const

const Field = ({ label, children }: { label: string; children: ReactNode }) => <label className="flex min-w-0 flex-col gap-1 text-[13px] font-semibold">{label}{children}</label>

/** Les agents à qui la confier ; `who` : celui qui la porte déjà n'y est pas. */
function Agents({ value, onChange, without, withHer = false }: { value: string; onChange: (name: string) => void; without?: string | null; withHer?: boolean }) {
  const team = useTeam().data, names = team ? everyRole(team).filter(one => one.isKnown && one.name !== without).map(one => one.name) : []
  return (
    <select required value={value} onChange={event => onChange(event.target.value)} className={`${FIELD} font-normal`}>
      <option value="">Choisir</option>{withHer && <option value={PERSON}>toi</option>}{names.map(one => <option key={one}>{one}</option>)}
    </select>
  )
}

function When({ task, act, onDone }: Given) {
  const [when, setWhen] = useState(task.column ?? 'now'), [due, setDue] = useState(task.due ?? ''), [priority, setPriority] = useState(task.priority ?? '')
  const [reminder, setReminder] = useState(task.reminders[0] ?? ''), others = task.reminders.slice(1)
  const send = () => act.mutate({ to: 'when', when, priority: priority || null, version: task.version, ...(when === 'later' ? {} : { due: due || null, reminders: [...(reminder ? [reminder] : []), ...others] }) }, { onSuccess: onDone })
  return (
    <form className="flex flex-col gap-3" onSubmit={event => { event.preventDefault(); send() }}>
      <div className="flex flex-wrap gap-3 *:flex-1 *:basis-40">
        <Field label="Quand"><select value={when} onChange={event => setWhen(event.target.value as typeof when)} className={`${FIELD} font-normal`}>{Object.entries(COLUMNS).map(([id, said]) => <option key={id} value={id}>{said}</option>)}</select></Field>
        <Field label="Priorité"><select value={priority} onChange={event => setPriority(event.target.value as typeof priority)} className={`${FIELD} font-normal`}>{Object.entries(PRIORITIES).map(([id, said]) => <option key={id} value={id}>{said}</option>)}</select></Field>
      </div>
      {when === 'later' ? (task.due || task.reminders.length > 0) && <p className="text-[13px] text-mute">Ses dates seront retirées.</p> : (
        <div className="flex flex-wrap gap-3 *:flex-1 *:basis-40">
          <Field label="Échéance"><input type="date" value={due} onChange={event => setDue(event.target.value)} className={`${FIELD} font-normal`} /></Field>
          <Field label="Rappel"><input type="date" value={reminder} onChange={event => setReminder(event.target.value)} className={`${FIELD} font-normal`} /></Field>
        </div>
      )}
      {others.length > 0 && when !== 'later' && <p className="text-[13px] text-mute">Autres rappels gardés : {others.map(one => dayText(one)).join(', ')}.</p>}
      <Button type="submit" variant="primary" className="self-start" disabled={act.isPending || (when === 'dated' && !due && !reminder && !others.length)}>Enregistrer</Button>
    </form>
  )
}

/** La confier : `assign`, l'agent la porte à la place de l'autre ; `delegate`, il la fait pour elle, qui en répond. */
function Give({ task, act, onDone, to }: Given & { to: 'assign' | 'delegate' }) {
  const [role, setRole] = useState(''), [text, setText] = useState('')
  const send = () => act.mutate({ to, role, ...(text.trim() && { text }), ...(to === 'assign' ? { version: task.version } : { upTo: task.upTo }) }, { onSuccess: onDone })
  return (
    <form className="flex flex-col gap-3" onSubmit={event => { event.preventDefault(); if (role) send() }}>
      <Field label={to === 'assign' ? 'Qui la porte désormais' : 'Qui la fait'}><Agents value={role} onChange={setRole} without={task.assignee} /></Field>
      <Field label="Un mot, si besoin"><textarea rows={2} value={text} onChange={event => setText(event.target.value)} className={`${FIELD} field-sizing-content resize-none py-2.5 font-normal`} /></Field>
      {task.guest && <p className="text-[13px]"><b>{task.guest}</b> lira ce que tu écris ici.</p>}
      {to === 'delegate' && <p className="text-[13px] text-mute">Tu en réponds toujours : l'agent la fait, la finit, et te rend la main s'il a besoin de toi.</p>}
      <Button type="submit" variant="primary" className="self-start" disabled={act.isPending || !role}>Confier</Button>
    </form>
  )
}

function AddStep({ task, act, onDone }: Given) {
  const [subject, setSubject] = useState(''), [role, setRole] = useState(task.assignee === PERSON ? '' : task.assignee ?? '')
  return (
    <form className="flex flex-col gap-3" onSubmit={event => { event.preventDefault(); if (subject.trim() && role) act.mutate({ to: 'steps', subject, role }, { onSuccess: onDone }) }}>
      <Field label="Ce qu'il faut faire"><input required maxLength={120} value={subject} onChange={event => setSubject(event.target.value)} className={`${FIELD} font-normal`} /></Field>
      {/* Une étape à elle n'existe qu'avec le délégué, que `can` annonce. */}
      <Field label="Qui s'en charge"><Agents value={role} onChange={setRole} withHer={task.can.includes('delegate')} /></Field>
      <Button type="submit" variant="primary" className="self-start" disabled={act.isPending || !subject.trim() || !role}>Ajouter l'étape</Button>
    </form>
  )
}

/** Ouvrir cette seule tâche à une personne qui n'est pas du groupe, ou la lui refermer. */
function OpenTo({ task }: Given) {
  const team = useTeam().data, found = useMembers(!!team?.hasAccount), act = useMembersAct(), [account, setAccount] = useState('')
  // Qui est déjà du groupe la lit là.
  const held = new Set(task.openedTo.map(one => one.account)), people = (found.data?.members ?? []).filter(one => !held.has(one.account) && !one.groups.some(it => it.group === task.group))
  const chosen = people.find(one => String(one.account) === account)
  if (found.isPending) return <p className="text-mute">Un instant…</p>
  return (
    <div className="flex flex-col gap-3">
      {task.openedTo.map(one => <div key={one.account} className="flex flex-col items-start gap-2"><span><b>{one.name}</b> la lit.</span><LastAccess name={one.name} /><Button disabled={act.isPending} onClick={() => act.mutate({ to: 'fermer', account: one.account, id: task.id })}>La lui fermer</Button></div>)}
      {people.length > 0 ? (
        <form className="flex flex-col gap-3" onSubmit={event => { event.preventDefault(); if (chosen) act.mutate({ to: 'ouvrir', account: chosen.account, id: task.id, upTo: task.upTo }, { onSuccess: () => setAccount('') }) }}>
          <Field label="À qui"><select required value={account} onChange={event => setAccount(event.target.value)} className={`${FIELD} font-normal`}><option value="">Choisir</option>{people.map(one => <option key={one.account} value={one.account}>{one.name}</option>)}</select></Field>
          {chosen && <p className="text-sm">{chosen.name} lira cette demande en entier, et tout ce qui s'y écrira. Rien d'autre du groupe ne s'ouvre. Les agents y sont anonymes, mais ce qu'ils écrivent peut citer un nom ou un groupe. Cette personne pourra y écrire et y répondre ; ses mots ne valent pas ton accord.</p>}
          <Button type="submit" variant="primary" className="self-start" disabled={act.isPending || !chosen}>{chosen ? `Ouvrir à ${chosen.name}` : 'Ouvrir'}</Button>
        </form>
      ) : !task.openedTo.length && <p className="text-mute">Personne à qui l'ouvrir : il faut être lié à toi, et ne pas être déjà du groupe.</p>}
      <Refused error={act.error} />
    </div>
  )
}

const FORMS: { gesture: Gesture; said: string; form: (given: Given) => ReactNode }[] = [
  { gesture: 'when', said: 'Quand, échéance, priorité', form: given => <When {...given} /> },
  { gesture: 'delegate', said: 'Confier à un agent', form: given => <Give {...given} to="delegate" /> },
  { gesture: 'assign', said: 'Confier à un autre agent', form: given => <Give {...given} to="assign" /> },
  { gesture: 'openTo', said: 'Ouvrir à une personne', form: given => <OpenTo {...given} /> },
  { gesture: 'step', said: 'Ajouter une étape', form: given => <AddStep {...given} /> },
]

/** Ce qui la règle. Une ligne par réglage permis, et un seul formulaire ouvert à la fois. */
export function TaskSettings({ task, act }: { task: WholeTask; act: Act }) {
  const [open, setOpen] = useState<Gesture | null>(null)
  const isHome = useIsHome(), can = new Set(task.can), forms = FORMS.filter(one => can.has(one.gesture) && (isHome || one.gesture !== 'openTo'))
  const facts = [
    task.responsible && task.delegate && ['Responsable', nameOf(task.responsible)], task.delegate && ['La fait', nameOf(task.delegate)],
    task.reminders.length > 0 && ['Rappels', task.reminders.map(one => dayText(one)).join(', ')], task.waitingFor && ['Pourquoi plus tard', task.waitingFor], task.owner && ['Suivie pour', task.owner],
    task.openedTo.length > 0 && ['Ouverte à', task.openedTo.map(one => one.name).join(', ')], task.ref && ['Renvoi', task.ref],
  ].filter(one => !!one) as [string, string][]
  if (!forms.length && !can.has('star') && !facts.length) return null
  const ROW = 'flex min-h-12 w-full items-center justify-between gap-3 text-left'
  return (
    <section aria-labelledby="settings">
      <h2 id="settings" className="border-b border-line pb-1 text-sm font-bold">Réglages</h2>
      {facts.length > 0 && <dl>{facts.map(([name, said]) => <div key={name} className="flex flex-wrap justify-between gap-x-4 border-b border-hair py-2.5"><dt className="text-mute">{name}</dt><dd className="min-w-0 wrap-anywhere">{said}</dd></div>)}</dl>}
      {can.has('star') && (
        <button type="button" aria-pressed={task.starred} disabled={act.isPending} onClick={() => act.mutate({ to: 'star', on: !task.starred })} className={`${ROW} border-b border-hair hover:underline`}>
          <span>{task.starred ? '★ Elle passe devant les autres' : '☆ La faire passer devant les autres'}</span>{task.starred && <span className="text-[13px] text-mute">retirer</span>}
        </button>
      )}
      {forms.map(({ gesture, said, form }) => (
        <div key={gesture} className="border-b border-hair">
          <button type="button" aria-expanded={open === gesture} onClick={() => setOpen(open === gesture ? null : gesture)} className={`${ROW} hover:underline`}><span>{said}</span><span aria-hidden className="text-mute">{open === gesture ? '−' : '+'}</span></button>
          {open === gesture && <div className="pt-1 pb-4">{form({ task, act, onDone: () => setOpen(null) })}</div>}
        </div>
      ))}
    </section>
  )
}
