import { useState } from 'react'
import { Link } from 'react-router'
import { stateText } from '@/components/State'
import { cn } from '@/lib/cn'
import { withOwnLinks } from '@/lib/links'
import { nameOf, PERSON, type WholeTask } from '@/lib/tasks'
import { clock } from '@/lib/time'

const SHOWN = 6
type Message = WholeTask['messages'][number]

/** Un message : le sien à droite, celui d'un autre à gauche ; un geste sans texte tient en une ligne. */
function Said({ one }: { one: Message }) {
  const isHers = one.author === PERSON
  const head = [one.author === null ? 'yah' : nameOf(one.author), one.to.length > 0 && `à ${one.to.map(nameOf).join(', ')}`, one.gesture, clock(one.at)].filter(Boolean).join(' · ')
  if (!one.text) return <li className="text-[13px] text-mute">{head}</li>
  return (
    <li className={cn('flex max-w-[70ch] flex-col', isHers && 'max-w-[85%] items-end self-end')}>
      <span className="text-[13px] text-mute">{head}</span>
      <p className={cn('wrap-anywhere whitespace-pre-wrap', isHers && 'mt-0.5 rounded-2xl bg-card px-3.5 py-2')}>{withOwnLinks(one.text)}</p>
    </li>
  )
}

/** L'échange. La demande, puis la suite ; long, son milieu se replie. */
export function TaskTalk({ messages }: { messages: Message[] }) {
  const [isWhole, setIsWhole] = useState(false)
  const hidden = isWhole ? 0 : Math.max(0, messages.length - 1 - SHOWN)
  const shown = hidden > 1 ? [messages[0]!, ...messages.slice(-SHOWN)] : messages
  return (
    <ol aria-label="L'échange" className="flex flex-col gap-4">
      {shown.flatMap((one, at) => [
        <Said key={one.id} one={one} />,
        ...(at === 0 && hidden > 1 ? [<li key="more"><button type="button" onClick={() => setIsWhole(true)} className="min-h-11 text-sm font-semibold hover:underline">Montrer {hidden} messages d'avant</button></li>] : []),
      ])}
    </ol>
  )
}

/** À son tour : ce qu'on lui demande et ce qui a suivi, entiers. `turnId` : le message qui lui a donné le tour. */
export const TaskAsked = ({ messages, turnId }: { messages: Message[]; turnId: number }) => (
  <ol aria-label="Ce qui t'est demandé" className="flex flex-col gap-4">{messages.filter(one => one.id >= turnId).map(one => <Said key={one.id} one={one} />)}</ol>
)

/** L'échange d'avant son tour, replié ; ouvert, le plus récent d'abord. */
export function TaskBefore({ messages, turnId }: { messages: Message[]; turnId: number }) {
  const [isOpen, setIsOpen] = useState(false)
  const before = messages.filter(one => one.id < turnId).reverse()
  if (!before.length) return null
  return (
    <div>
      <button type="button" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)} className="min-h-11 text-sm font-semibold hover:underline">
        {isOpen ? "Replier l'échange d'avant" : `L'échange d'avant · ${before.length} message${before.length > 1 ? 's' : ''}`}
      </button>
      {isOpen && <ol aria-label="L'échange d'avant" className="mt-2 flex flex-col gap-4">{before.map(one => <Said key={one.id} one={one} />)}</ol>}
    </div>
  )
}

/** Les étapes d'une tâche découpée, chacune avec qui la porte. */
export function TaskSteps({ task, search }: { task: WholeTask; search: string }) {
  if (!task.steps.length) return null
  return (
    <section aria-labelledby="steps">
      <h2 id="steps" className="text-sm font-bold">Étapes <span className="font-normal text-mute">{task.stepsClosed} sur {task.stepsTotal}</span></h2>
      <span aria-hidden className="mt-1.5 block h-1 overflow-hidden rounded-full bg-hair"><span className="block h-full bg-run" style={{ width: `${100 * task.stepsClosed / task.stepsTotal}%` }} /></span>
      <ul>
        {task.steps.map(one => (
          <li key={one.id} className="border-b border-hair">
            <Link to={`/taches/${one.id}${search}`} className="flex min-h-11 flex-col justify-center py-2 hover:bg-card">
              <span className={cn('wrap-anywhere', (one.tone === 'done' || one.tone === 'dropped') && 'text-mute')}>{one.tone === 'done' && <span aria-hidden className="text-run">✓ </span>}{one.subject}</span>
              <span className="text-[13px] text-mute">{nameOf(one.role)} · <span className={one.tone === 'working' || one.tone === 'waiting' ? stateText(one.tone) : undefined}>{one.said}</span></span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
