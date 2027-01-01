import { useState } from 'react'
import { type Member, type Members, type Place, useMembersAct } from '@/api/members'
import { LastAccess } from '@/components/LastAccess'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { Grants, listed } from './Grants'
import { Invitations, Invite } from './Invite'
import { dayText } from '@/lib/todos'
import { at } from '@/lib/place'

/** Une personne du groupe : sa place, la changer, la retirer. Ce qui lui reste ouvert ailleurs se dit avant de la retirer. */
function Person({ one, group, today }: { one: Member; group: string; today: string }) {
  const act = useMembersAct(), [open, setOpen] = useState<'place' | 'leave' | null>(null), [isLeft, setIsLeft] = useState(false)
  const held = one.groups.find(it => it.group === group), other: Place = held?.place === 'intervenant' ? 'observateur' : 'intervenant'
  if (!held && !isLeft) return null
  const tasks = one.tasks.length > 0 && (
    <div className="flex flex-col gap-1 text-sm">
      <p>{one.name} garde {one.tasks.length > 1 ? 'ces tâches, ouvertes seules' : 'cette tâche, ouverte seule'} :</p>
      <ul>{one.tasks.map(task => <li key={task.id} className="flex min-h-11 flex-wrap items-center justify-between gap-2 border-b border-hair py-1"><span className="min-w-0 flex-1 wrap-anywhere">{task.title}</span><Button disabled={act.isPending} onClick={() => act.mutate({ to: 'fermer', account: one.account, id: task.id })}>Fermer</Button></li>)}</ul>
    </div>
  )
  if (!held) return tasks ? <li className="flex flex-col gap-2 border-b border-hair py-3"><p role="status"><b>{one.name}</b> n'est plus dans ce groupe.</p>{tasks}<LastAccess name={one.name} /><Refused error={act.error} /></li> : null
  return (
    <li className="flex flex-col gap-2.5 border-b border-hair py-2">
      <div className="flex min-h-11 flex-wrap items-center gap-x-3">
        <span className="min-w-0 flex-1"><b className="block wrap-anywhere">{one.name}</b><span className="text-[13px] text-mute">{held.place}, depuis {dayText(held.since, today)}</span></span>
        <button type="button" aria-expanded={open === 'place'} onClick={() => setOpen(open === 'place' ? null : 'place')} aria-label={`Changer la place de ${one.name}`} className="min-h-11 text-sm font-semibold hover:underline">Changer</button>
        <button type="button" aria-expanded={open === 'leave'} onClick={() => setOpen(open === 'leave' ? null : 'leave')} aria-label={`Retirer ${one.name}`} className="min-h-11 text-sm font-semibold text-fail hover:underline">Retirer</button>
      </div>
      {open === 'place' && (
        <>
          <Grants names={[one.name]} place={other} group={group} />
          {other === 'observateur' && <p className="text-sm">Ses tâches ouvertes reviennent à qui les avait demandées.</p>}
          <Button variant="primary" className="self-start whitespace-normal" disabled={act.isPending} onClick={() => act.mutate({ to: 'place', accounts: [one.account], group, place: other }, { onSuccess: () => setOpen(null) })}>Faire de {one.name} un {other}</Button>
        </>
      )}
      {open === 'leave' && (
        <>
          <p className="text-sm">{one.name} ne verra plus rien de ce groupe. Ses tâches ouvertes ici reviennent à qui les avait demandées.</p>
          <LastAccess name={one.name} />
          {tasks}
          <Button className="self-start whitespace-normal text-fail" disabled={act.isPending} onClick={() => act.mutate({ to: 'retirer', account: one.account, group }, { onSuccess: () => { setOpen(null); setIsLeft(true) } })}>Retirer {one.name} du groupe</Button>
        </>
      )}
      <Refused error={act.error} />
    </li>
  )
}

/** Faire entrer une ou plusieurs personnes à qui elle est liée : aucune n'est cochée d'avance, et leurs noms se redisent avant le bouton. */
function Bring({ people, group }: { people: Member[]; group: string }) {
  const act = useMembersAct(), [isOpen, setIsOpen] = useState(false), [accounts, setAccounts] = useState<number[]>([]), [place, setPlace] = useState<Place | ''>('')
  // Ce qui part est ce que le bouton nomme : une personne cochée puis sortie de la liste n'en est plus.
  const picked = people.filter(one => accounts.includes(one.account)), names = picked.map(one => one.name)
  if (!isOpen) return <Button className="self-start" onClick={() => setIsOpen(true)}>Faire entrer quelqu'un</Button>
  if (!people.length) return <p className="text-sm text-mute">Toutes les personnes à qui tu es lié sont déjà ici. Pour en lier une autre : <a href={at('/personnes')} className="font-semibold text-ink underline">Entre vous</a>.</p>
  return (
    <form className="flex flex-col gap-3 rounded-2xl border border-line p-3.5"
      onSubmit={event => { event.preventDefault(); if (names.length && place) act.mutate({ to: 'place', accounts: picked.map(one => one.account), group, place }, { onSuccess: () => { setIsOpen(false); setAccounts([]); setPlace('') } }) }}>
      <fieldset><legend className="text-[13px] font-semibold">Qui</legend>
        {people.map(one => (
          <label key={one.account} className="flex min-h-11 items-center gap-3 border-b border-hair"><input type="checkbox" className="size-5 shrink-0 accent-primary" checked={accounts.includes(one.account)}
            onChange={({ target }) => setAccounts(now => (target.checked ? [...now, one.account] : now.filter(it => it !== one.account)))} /><span className="min-w-0 wrap-anywhere">{one.name}</span></label>
        ))}
      </fieldset>
      <label className="flex flex-col gap-1 text-[13px] font-semibold">À quelle place
        <select required value={place} onChange={event => setPlace(event.target.value as Place)} className={`${FIELD} font-normal`}><option value="">Choisir</option><option value="intervenant">Intervenant : lit, écrit, reçoit des tâches</option><option value="observateur">Observateur : lit, sans rien écrire</option></select>
      </label>
      {names.length > 0 && place && <Grants names={names} place={place} group={group} />}
      <div className="flex flex-wrap gap-2"><Button type="submit" variant="primary" className="whitespace-normal" disabled={act.isPending || !names.length || !place}>{names.length ? `Faire entrer ${listed(names)}` : 'Faire entrer'}</Button><Button variant="ghost" onClick={() => setIsOpen(false)}>Annuler</Button></div>
      <Refused error={act.error} />
    </form>
  )
}

/** Les personnes d'un groupe, elle comprise. */
export function People({ found, group, me, today }: { found: Members; group: string; me: string; today: string }) {
  const isIn = (one: Member) => one.groups.some(it => it.group === group), inside = found.members.filter(isIn)
  return (
    <section aria-label="Personnes" className="flex flex-col gap-3">
      <div>
        <h2 className="border-b border-line pb-1.5 text-sm font-bold">Personnes <span className="font-normal text-mute">{inside.length + 1}</span></h2>
        <ul>
          <li className="flex min-h-14 items-center justify-between gap-3 border-b border-hair py-2"><b>{me}</b><span className="text-[13px] text-mute">toi, responsable</span></li>
          {found.members.map(one => <Person key={one.account} one={one} group={group} today={today} />)}
        </ul>
      </div>
      {found.canInvite && <Invitations invited={found.invited.filter(one => one.group === group)} today={today} />}
      <div className="flex flex-wrap items-start gap-2 empty:hidden">
        {found.members.length > 0 && <Bring people={found.members.filter(one => !isIn(one))} group={group} />}
        {found.canInvite && <Invite group={group} />}
      </div>
      {!found.members.length && !found.canInvite && <p className="text-sm text-mute">Pour faire entrer quelqu'un, lie-toi d'abord à cette personne : <a href={at('/personnes')} className="font-semibold text-ink underline">Entre vous</a>.</p>}
    </section>
  )
}
