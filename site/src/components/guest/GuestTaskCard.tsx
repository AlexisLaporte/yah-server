import { useState } from 'react'
import { type Gesture, type GuestTask, useGuestGesture } from '@/api/guest'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'

// Les phrases de la page /groupes/chez (yah/ui_groups.py) : elle n'en lit pas plus ici que là-bas.
const SHOWN = 3
const STATES = { faite: 'fait', abandonnee: 'abandonné' } as const

function why(task: GuestTask, owner: string): string | null {
  if (task.hidden === 'personne') return `${owner} l'a écrite à un agent : tu n'en vois que l'état et qui la porte.`
  if (task.hidden === 'prive' || task.hidden === 'ailleurs') return `Elle vient d'un ${task.hidden === 'prive' ? 'rôle privé' : 'autre groupe'} : tu n'en vois que l'état et qui la porte.`
  return null
}

const Said = ({ by, text }: { by: string; text: string }) => <div><p className="text-[13px] text-mute">{by}</p><p className="wrap-anywhere whitespace-pre-wrap">{text}</p></div>

function Talk({ task, owner }: { task: GuestTask; owner: string }) {
  const [isWhole, setIsWhole] = useState(false), hidden = why(task, owner)
  if (hidden) return <p className="text-mute">{hidden}</p>
  const older = task.messages.length - SHOWN, shown = isWhole ? task.messages : task.messages.slice(-SHOWN)
  const hasWords = !!(task.text || task.messages.length || task.result)
  return (
    <>
      {task.hidden === 'avant' && <p className="text-mute">{hasWords ? "Écrite avant ton arrivée, tu n'en lis que la suite." : "Écrite avant ton arrivée : tu n'en vois pas le texte."}</p>}
      {task.hidden !== 'avant' && !hasWords && <p className="text-mute">Rien d'autre que son titre.</p>}
      {task.text && <Said by={`Demandé par ${task.author}`} text={task.text} />}
      {!isWhole && older > 0 && <button type="button" onClick={() => setIsWhole(true)} className="min-h-11 self-start text-sm font-semibold hover:underline">{older} message{older > 1 && 's'} plus ancien{older > 1 && 's'} ›</button>}
      {shown.map(one => <Said key={one.id} by={one.author} text={one.text} />)}
      {task.result && <Said by="Résultat" text={task.result} />}
    </>
  )
}

/** Les gestes que le serveur lui ouvre (`can`), et eux seuls. */
function Gestures({ task, account, group }: { task: GuestTask; account: number; group: string | null }) {
  const act = useGuestGesture(account, group), [draft, setDraft] = useState({ text: '', version: task.version }), { text } = draft
  // Changée pendant qu'elle écrit : son texte reste, et ne part qu'après qu'elle l'a relue.
  const hasMoved = !!text && draft.version !== task.version
  const setText = (next: string) => setDraft(now => ({ text: next, version: now.text ? now.version : task.version }))
  if (!task.can.length && !text) return null
  const has = (one: Gesture['gesture']) => task.can.includes(one)
  const move = (gesture: Gesture['gesture'], said = text.trim()) => act.mutate({ id: task.id, gesture, text: said, version: task.version }, { onSuccess: () => setDraft({ text: '', version: task.version }) })
  const label = task.isShared ? (task.isMine ? `Ta réponse à ${task.partner}, qui la reprend, ou ce qui est fait` : 'Un mot, ou ce qui est fait')
    : task.isMine ? 'Ta réponse, ou ce qui est fait' : task.isAsked ? 'Un mot, si besoin' : 'Un mot dans cette tâche'
  const write = task.isShared || task.isMine ? 'Répondre' : task.isAsked ? 'Ajouter un mot' : 'Écrire'
  const drop = task.isShared ? 'Abandonner' : task.isMine ? 'Refuser' : 'Retirer ma demande'
  const options = task.isShared && has('ecrire') ? task.options : []
  return (
    <div className="flex flex-col gap-2">
      {options.length > 0 && <div className="flex flex-wrap gap-2">{options.map((option, rank) => <Button key={option} variant={rank === 0 ? 'primary' : 'outline'} className="py-2 whitespace-normal" disabled={act.isPending || hasMoved} onClick={() => move('ecrire', option)}>{option}</Button>)}</div>}
      <label className="flex flex-col gap-1 text-[13px] font-semibold">{label}
        <textarea value={text} onChange={event => setText(event.target.value)} rows={2} className="field-sizing-content w-full resize-none rounded-xl bg-card px-3 py-2.5 text-base font-normal" />
      </label>
      {hasMoved && (
        <div role="status" className="flex flex-col gap-2 rounded-xl bg-card p-3.5 text-sm">
          <p><b>La tâche a changé pendant que tu écrivais.</b> Relis-la au-dessus ; ton texte est gardé.</p>
          {task.can.length > 0 && <Button className="self-start whitespace-normal" onClick={() => { act.reset(); setDraft({ text, version: task.version }) }}>J'ai lu, garder le mien</Button>}
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        {has('faite') && task.isMine && !task.isShared && <Button variant="primary" disabled={act.isPending || hasMoved} onClick={() => move('faite')}>C'est fait</Button>}
        {has('ecrire') && <Button variant={task.isShared ? (options.length ? 'outline' : 'primary') : task.isMine || task.isAsked ? 'outline' : 'primary'} disabled={act.isPending || hasMoved || !text.trim()} onClick={() => move('ecrire')}>{write}</Button>}
        {has('faite') && task.isShared && <Button disabled={act.isPending || hasMoved} onClick={() => move('faite')}>C'est fait</Button>}
        {has('abandonnee') && <Button variant="ghost" disabled={act.isPending || hasMoved} onClick={() => move('abandonnee')}>{drop}</Button>}
      </div>
      <Refused error={act.error} />
    </div>
  )
}

function Facts({ task }: { task: GuestTask }) {
  const isOpen = task.status === 'ouverte', who = `${task.carrier}${task.isAgent ? ', agent' : ''}`
  const state = task.status === 'ouverte' ? (task.isLater ? 'plus tard' : null) : STATES[task.status]
  return (
    <span className="flex flex-wrap gap-x-2 text-[13px] text-mute">
      {task.isShared && isOpen ? <><span>toi et {task.isMine ? task.partner : task.carrier}</span>{task.isMine ? <b className="text-wait">à toi de jouer</b> : <span>au tour de {task.carrier}</span>}</> : !task.isMine && <span>{who}</span>}
      {state && <span>{state}</span>}
      {task.isUrgent && <b className="text-fail">urgent</b>}
      {task.due && <span>pour le {task.due.split('-').reverse().join('/')}</span>}
    </span>
  )
}

/** Une tâche, repliée sur son titre. `group` nul : ouverte seule à elle. */
export function GuestTaskCard({ task, account, owner, group, isShown, onToggle }: { task: GuestTask; account: number; owner: string; group: string | null; isShown: boolean; onToggle?: () => void }) {
  return (
    <section aria-label={task.title} className={cn('border-b border-hair', isShown && 'pb-4')}>
      <button type="button" aria-expanded={isShown} onClick={onToggle} className="flex min-h-14 w-full flex-col justify-center py-2 text-left">
        <b className="wrap-anywhere">{task.title}</b><Facts task={task} />
      </button>
      {isShown && (
        <div className="flex flex-col gap-3">
          <Talk task={task} owner={owner} />
          <Gestures task={task} account={account} group={group} />
          <p className="text-[13px] text-mute">Tâche n° {task.id}</p>
        </div>
      )}
    </section>
  )
}
