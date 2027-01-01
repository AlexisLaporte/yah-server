import { useState } from 'react'
import { Link } from 'react-router'
import { type Group, useNewTask } from '@/api/groups'
import type { Project } from '@/api/queries'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { PERSON } from '@/lib/tasks'

/** Donner une tâche dans ce groupe : ce qu'il faut faire, puis à qui. À une personne, un agent peut la porter avec elle. */
export function NewTask({ group, project }: { group: Group; project: Project }) {
  const add = useNewTask(), [subject, setSubject] = useState(''), [text, setText] = useState(''), [who, setWho] = useState(''), [mate, setMate] = useState('')
  const agents = project.roles.filter(one => one.isKnown).map(one => one.name)
  // Un observateur lit : il ne reçoit pas de tâche.
  const people = group.people.filter(one => one.place === 'intervenant').map(one => one.name)
  const [kind, name] = [who.slice(0, 1), who.slice(2)], isHuman = kind === 'h', guest = isHuman && name !== PERSON ? name : null
  const send = () => add.mutate({ subject, group: group.name, ...(text.trim() && { text }), ...(isHuman ? { human: name, ...(mate && { role: mate }) } : { role: name }) },
    { onSuccess: () => { setSubject(''); setText(''); setMate('') } })
  return (
    <form className="flex flex-col gap-2 rounded-2xl border border-line p-2.5 focus-within:border-ink" onSubmit={event => { event.preventDefault(); if (subject.trim() && who) send() }}>
      <input value={subject} onChange={event => setSubject(event.target.value)} maxLength={120} aria-label="Nouvelle tâche" placeholder="Ajouter une tâche" className="min-h-11 bg-transparent px-1.5 text-base outline-none" />
      {subject && (
        <>
          <textarea rows={2} value={text} onChange={event => setText(event.target.value)} aria-label="Le détail" placeholder="Le détail, si besoin" className={`${FIELD} field-sizing-content resize-none py-2.5`} />
          <div className="flex flex-wrap gap-2">
            <select required value={who} onChange={event => { setWho(event.target.value); setMate('') }} aria-label="Pour qui" className={`${FIELD} flex-1 basis-40`}>
              <option value="">Pour qui ?</option>
              <optgroup label="Personnes"><option value={`h:${PERSON}`}>Toi</option>{people.map(one => <option key={one} value={`h:${one}`}>{one}</option>)}</optgroup>
              {agents.length > 0 && <optgroup label="Agents">{agents.map(one => <option key={one} value={`a:${one}`}>{one}</option>)}</optgroup>}
            </select>
            {isHuman && agents.length > 0 && <select value={mate} onChange={event => setMate(event.target.value)} aria-label="Avec un agent" className={`${FIELD} flex-1 basis-40`}><option value="">Sans agent</option>{agents.map(one => <option key={one} value={one}>avec {one}</option>)}</select>}
            <Button type="submit" variant="primary" disabled={add.isPending || !who}>Ajouter</Button>
          </div>
          {guest && <p className="px-1 text-[13px]"><b>{guest}</b>, dans « {group.name} », lira cette tâche dès que tu l'ajoutes, puis tout ce qui s'y écrira.</p>}
        </>
      )}
      {add.data && !subject && <p role="status" className="px-1.5 text-[13px] text-mute">Ajoutée : <Link to={`/taches/${add.data.id}?${add.variables.human === PERSON ? 'voir=toi&' : ''}groupe=${encodeURIComponent(group.name)}`} className="font-semibold underline">{add.data.subject}</Link></p>}
      <Refused error={add.error} />
    </form>
  )
}
