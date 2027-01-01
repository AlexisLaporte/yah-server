import { TaskLink } from '@/components/task/TaskLink'
import { useState } from 'react'
import { Link } from 'react-router'
import { useAnswer, useResume, useUndo } from '@/api/queries'
import type { components } from '@/api/schema'
import { cn } from '@/lib/cn'
import { openCard } from '@/lib/card'
import { withOwnLinks } from '@/lib/links'
import { talkLink } from '@/lib/roles'
import { PERSON } from '@/lib/tasks'
import { lasting } from '@/lib/time'
import { dayText } from '@/lib/todos'
import { Button } from './ui/button'

type Schemas = components['schemas']
/** Ce qu'elle vient de faire : où c'est parti, et de quoi y revenir. */
export type Act = { id: number; said: string; canUndo?: boolean }

const SHOWN = 5

/** Un agent se reconnaît partout de la même façon : une pastille carrée, son nom, et le mot. */
export const Agent = ({ name: given, group, isHuman: isPerson = false }: { name: string | null; group?: string | null; isHuman?: boolean }) => {
  // Une tâche qu'on s'est donnée vient d'elle, pas d'un agent.
  const name = given === PERSON ? 'toi' : given, isHuman = isPerson || given === PERSON
  return <span className="inline-flex min-w-0 items-center gap-2 text-[13px]">
    <span aria-hidden className="flex size-6 shrink-0 items-center justify-center rounded-md bg-card text-[10px] font-bold">{(name ?? '?').slice(0, 2).toUpperCase()}</span>
    <span className="min-w-0"><b>{name ?? 'sans rôle'}</b> <span className="text-mute">{!isHuman && 'agent'}{group && group !== '_' && ` · ${group}`}</span></span>
  </span>
}

export const Problem = ({ error }: { error: Error | null }) => error && <p role="alert" className="mt-2 text-sm text-fail">Pas envoyé : {error.message}</p>

/** Ce que dit la demande, entier : on ne répond pas à ce qu'on n'a pas lu. Puis l'échange. */
export const Told = ({ text, id }: { text: string; id: number }) => (
  <>
    {text && <p className="mt-2 max-w-[70ch] wrap-anywhere whitespace-pre-wrap">{withOwnLinks(text)}</p>}
    <p><TaskLink id={id} old="boite" className="flex min-h-11 items-center text-sm text-mute hover:underline">Tout l'échange ›</TaskLink></p>
  </>
)

/** Dit ce qui vient de se passer, au bas de l'écran où qu'elle en soit de la page. */
export function Notice({ act, onClose }: { act: Act; onClose: () => void }) {
  const undo = useUndo()
  return (
    <div role="status" className="sticky bottom-3 z-10 mt-4 rounded-xl border border-line bg-card px-4 py-1.5 text-sm shadow-lg">
      <p className="flex items-center gap-x-3">
        <span className="min-w-0 flex-1 py-1.5 wrap-anywhere">{act.said}</span>
        {act.canUndo ? <button type="button" disabled={undo.isPending} onClick={() => undo.mutate(act.id, { onSuccess: onClose })} className="min-h-11 shrink-0 font-semibold underline underline-offset-2">Annuler</button>
          : <TaskLink id={act.id} old="boite" className="flex min-h-11 shrink-0 items-center font-semibold underline underline-offset-2">Revoir</TaskLink>}
        <button type="button" onClick={onClose} aria-label="Fermer ce message" className="-mr-3 size-11 shrink-0">✕</button>
      </p>
      <Problem error={undo.error} />
    </div>
  )
}

/** Une décision : la question, et ses réponses. Une autre réponse, ou une précision, s'écrit sur la page de la demande. */
export function Decision({ asked, onAct, isOpen }: { asked: Schemas['Asked']; onAct: (one: Act) => void; isOpen?: boolean }) {
  const answer = useAnswer()
  return (
    <section aria-label={asked.subject} aria-current={isOpen || undefined} onClick={openCard} className={cn('mt-3 cursor-pointer rounded-2xl border border-wait-dot p-4 lg:px-5', isOpen && 'bg-card ring-2 ring-wait-dot')}>
      <p className="text-[13px] text-mute"><b className="text-wait">Question</b> · depuis {lasting(asked.since)}</p>
      <h3 className="mt-1 text-lg leading-snug font-bold wrap-anywhere"><TaskLink id={asked.id} old="boite" className="hover:underline">{asked.subject}</TaskLink></h3>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-3"><Agent name={asked.role} group={asked.group} isHuman={asked.isHuman || asked.isOwn} />{asked.blocking && <span className="text-[13px] font-semibold text-fail">arrêté sans ta réponse</span>}</p>
      <Told text={asked.text} id={asked.id} />
      <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
        {asked.options.map((option, choice) => (
          <Button key={option} variant={choice === 0 ? 'primary' : 'outline'} disabled={answer.isPending || answer.isSuccess} className="py-2 whitespace-normal sm:shrink"
            onClick={() => answer.mutate({ id: asked.id, upTo: asked.upTo, choice }, { onSuccess: () => onAct({ id: asked.id, said: `« ${option} » : réponse envoyée à ${asked.role ?? 'la session'}.` }) })}>{option}</Button>
        ))}
        <TaskLink id={asked.id} old="boite" className="flex min-h-11 items-center px-1 text-sm font-semibold hover:underline">Répondre autre chose ›</TaskLink>
      </div>
      <Problem error={answer.error} />
    </section>
  )
}

/** Les questions ouvertes à l'écran d'un agent : elles s'y répondent. */
export const Screens = ({ screens }: { screens: Schemas['AtScreen'][] }) => screens.map(it => (
  <Link key={it.role} to={talkLink(it.role)} reloadDocument className="mt-3 flex min-h-14 items-center justify-between gap-3 rounded-2xl border border-wait-dot px-4 py-2 lg:px-5">
    <span><Agent name={it.role} group={it.group} /><span className="block font-semibold">Une question attend à son écran depuis {lasting(it.since)}</span></span>
    <span className="shrink-0 text-sm font-semibold">Voir ›</span>
  </Link>
))

/** Des tâches de ses agents, commencées et pas finies : rien n'y est à faire par elle, sauf relancer si elle le veut. Aucune couleur d'alerte. */
export function Halted({ stopped, today }: { stopped: Schemas['Stopped'][]; today: string }) {
  const [isWhole, setIsWhole] = useState(false)
  if (!stopped.length) return null
  const more = stopped.length - SHOWN
  return (
    <section aria-labelledby="halted" className="mt-9 rounded-2xl border border-hair px-4 pt-3.5 pb-1 lg:px-5">
      <h2 id="halted" className="font-bold">Tâches de tes agents sans activité <span className="font-normal text-mute">{stopped.length}</span></h2>
      <p className="pb-2 text-sm text-mute">Commencées, pas finies. Tu n'as rien à faire, sauf si tu veux en relancer une.</p>
      <ul>{(isWhole ? stopped : stopped.slice(0, SHOWN)).map(it => <HaltedRow key={it.id} it={it} today={today} />)}</ul>
      {!isWhole && more > 0 && <button type="button" onClick={() => setIsWhole(true)} className="min-h-11 text-sm font-semibold hover:underline">Voir {more > 1 ? `les ${more} autres` : "l'autre"}</button>}
    </section>
  )
}

function HaltedRow({ it, today }: { it: Schemas['Stopped']; today: string }) {
  const resume = useResume()
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-hair py-2.5">
      <span className="min-w-0 flex-[1_1_240px]">
        <TaskLink id={it.id} className="block wrap-anywhere hover:underline">{it.subject}</TaskLink>
        <span className="flex flex-wrap items-center gap-x-3">
          <Agent name={it.role} group={it.group} />
          <span className="text-[13px] text-mute">sans activité depuis {lasting(it.since)}</span>
          {it.due && <span className="text-[13px] text-mute">{it.due < today ? '' : 'pour '}{dayText(it.due, today)}</span>}
        </span>
      </span>
      <Button className="bg-desk" aria-label={`Relancer ${it.role} : ${it.subject}`} disabled={resume.isPending || resume.isSuccess} onClick={() => resume.mutate(it.id)}>{resume.isSuccess ? 'Relancé' : 'Relancer'}</Button>
      <Problem error={resume.error} />
    </li>
  )
}
