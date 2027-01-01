import { TaskLink } from '@/components/task/TaskLink'
import { useState } from 'react'
import { useAnswer, useFinish, useHandOver, usePutOff } from '@/api/queries'
import type { components } from '@/api/schema'
import { openCard } from '@/lib/card'
import { cn } from '@/lib/cn'
import { lasting } from '@/lib/time'
import { dayText, nextDay } from '@/lib/todos'
import { Agent, Problem, Told, type Act } from './Awaiting'
import { Button } from './ui/button'

/** Une tâche qu'un agent lui confie, seule ou à deux : la dire faite ne demande aucun mot. */
export function Confided({ task, today, onAct, isOpen }: { task: components['schemas']['Asked']; today: string; onAct: (one: Act) => void; isOpen?: boolean }) {
  const finish = useFinish(), answer = useAnswer(), handOver = useHandOver(), putOff = usePutOff(), [on, setOn] = useState<string | null>(null), [isWriting, setIsWriting] = useState(false), [text, setText] = useState('')
  const who = task.role ?? 'la session', isBusy = finish.isPending || finish.isSuccess || answer.isPending || answer.isSuccess || handOver.isPending || handOver.isSuccess || putOff.isPending || putOff.isSuccess
  const send = () => answer.mutate({ id: task.id, upTo: task.upTo, text }, {
    onSuccess: () => onAct({ id: task.id, said: task.isShared ? `Réponse envoyée à ${who}, qui reprend la tâche.` : `Réponse envoyée à ${who}. La tâche est finie.` }),
  })
  // Un rendez-vous se range jusqu'à son jour ; sans date à venir, elle choisit le sien.
  const later = task.due && task.due > today ? task.due : null
  const range = (until: string) => putOff.mutate({ id: task.id, upTo: task.upTo, until }, { onSuccess: () => onAct({ id: task.id, said: `Rangée : elle revient ${dayText(until, today)}.` }) })
  return (
    <section aria-label={task.subject} aria-current={isOpen || undefined} onClick={openCard} className={cn('mt-3 cursor-pointer rounded-2xl border border-line p-4 lg:px-5', isOpen && 'border-ink bg-card ring-1 ring-ink')}>
      <p className="text-[13px] text-mute">
        <b className="text-ink">{task.isShared ? 'Tâche à deux, à ton tour' : 'Tâche pour toi'}</b> · depuis {lasting(task.since)}
        {task.due && <span className={cn(task.due <= today && 'font-semibold text-fail')}> · {dayText(task.due, today)}</span>}{task.isUrgent && <b className="text-fail"> · urgent</b>}
      </p>
      <h3 className="mt-1 text-lg leading-snug font-bold wrap-anywhere"><TaskLink id={task.id} old="boite" className="hover:underline">{task.subject}</TaskLink></h3>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-3"><Agent name={task.role} group={task.group} isHuman={task.isHuman || task.isOwn} />{task.blocking && <span className="text-[13px] font-semibold text-fail">arrêté tant que ce n'est pas fait</span>}</p>
      <Told text={task.text} id={task.id} />
      {task.unseen > 0 && (
        <TaskLink id={task.id} old="boite" className="mt-1 flex min-h-11 items-center text-sm font-semibold text-wait hover:underline">
          {task.unseen > 1 ? `${task.unseen} messages d'avant, que tu n'as pas lus` : "Un message d'avant, que tu n'as pas lu"} ›
        </TaskLink>
      )}
      {isWriting ? (
        <form className="mt-3" onSubmit={event => { event.preventDefault(); if (text.trim()) send() }}>
          <textarea autoFocus value={text} onChange={event => setText(event.target.value)} rows={3} aria-label={`Ta réponse à ${who}`} placeholder={`Ta réponse à ${who}`}
            className="field-sizing-content w-full resize-none rounded-xl bg-card px-3 py-2.5 text-base" />
          <p className="mb-2 text-[13px] text-mute">{task.isShared ? `${who} la reçoit et reprend la tâche.` : `${who} la reçoit, et la tâche est finie.`}</p>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={isBusy || !text.trim()}>Envoyer</Button>
            <Button variant="ghost" onClick={() => setIsWriting(false)}>Annuler</Button>
          </div>
        </form>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          {task.options.map((option, choice) => (
            <Button key={option} variant={choice === 0 ? 'primary' : 'outline'} className="w-full py-2 whitespace-normal sm:w-auto" disabled={isBusy}
              onClick={() => answer.mutate({ id: task.id, upTo: task.upTo, choice }, { onSuccess: () => onAct({ id: task.id, said: `« ${option} » : réponse envoyée à ${who}, qui reprend la tâche.` }) })}>{option}</Button>
          ))}
          <Button variant={task.options.length ? 'outline' : 'primary'} className="flex-1 sm:flex-none sm:px-6" disabled={isBusy}
            onClick={() => finish.mutate({ id: task.id, upTo: task.upTo }, { onSuccess: () => onAct({ id: task.id, said: `C'est fait : ${who} le sait.`, canUndo: true }) })}>C'est fait</Button>
          <Button className="flex-1 sm:flex-none sm:px-6" disabled={isBusy} onClick={() => setIsWriting(true)}>Répondre</Button>
          {task.canHandOver && <Button className="flex-1 sm:flex-none sm:px-6" disabled={isBusy}
            onClick={() => handOver.mutate({ id: task.id, upTo: task.upTo }, { onSuccess: () => onAct({ id: task.id, said: `Rendue à ${who}, qui la fait seul.` }) })}>Non, fais-le toi</Button>}
          <Button variant="ghost" disabled={isBusy} onClick={() => (later ? range(later) : setOn(on ? null : nextDay(today)))} aria-expanded={later ? undefined : on !== null}>
            {later ? `Lu, revient ${dayText(later, today)}` : 'Plus tard'}
          </Button>
          {on !== null && (
            <form className="flex w-full flex-wrap items-center gap-2" onSubmit={event => { event.preventDefault(); range(on) }}>
              <input type="date" required min={nextDay(today)} value={on} onChange={event => setOn(event.target.value)} aria-label="Le jour où elle revient" className="min-h-11 rounded-full border border-line bg-desk px-3.5 text-base lg:text-sm" />
              <Button type="submit" disabled={isBusy || !on}>Ranger jusque-là</Button>
            </form>
          )}
        </div>
      )}
      <Problem error={finish.error ?? answer.error ?? handOver.error ?? putOff.error} />
    </section>
  )
}
