import { PLACE } from '@/lib/place'
import { useEffect, useState } from 'react'
import type { useGesture } from '@/api/tasks'
import { Later } from '@/components/Later'
import { Moot } from '@/components/Moot'
import { Button } from '@/components/ui/button'
import { answerSaid, nameOf, type WholeTask } from '@/lib/tasks'

export type Act = ReturnType<typeof useGesture>
type Given = { task: WholeTask; act: Act; today: string }

/** Ce qu'elle peut faire d'un appui. Le geste attendu d'abord, « Plus tard » à côté, le reste sous « Autre chose ». */
export function TaskAct({ task, act, today }: Given) {
  const [isMore, setIsMore] = useState(false)
  const can = new Set(task.can), { upTo } = task, isBusy = act.isPending
  const go = (to: string, given: Record<string, unknown> = {}) => act.mutate({ to, ...given }, { onSuccess: () => setIsMore(false) })
  const options = can.has('answer') ? task.options : []
  const isHers = task.assignee === 'personne'
  const isAway = isHers && task.column === 'dated'
  const others = [
    can.has('done') && !isHers && { said: "C'est fait", go: () => go('done', { upTo }) },
  ].filter(one => !!one)
  if (!options.length && !others.length && !['done', 'close', 'read', 'undo', 'putOff', 'handOver'].some(one => can.has(one as 'done'))) return null
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        {options.map((option, choice) => (
          <Button key={option} variant={choice === 0 ? 'primary' : 'outline'} disabled={isBusy} className="w-full py-2 whitespace-normal sm:w-auto sm:shrink" onClick={() => go('answer', { choice, upTo })}>{option}</Button>
        ))}
        {can.has('done') && isHers && <Button variant={options.length ? 'outline' : 'primary'} disabled={isBusy} onClick={() => go('done', { upTo })}>C'est fait</Button>}
        {can.has('close') && <Moot isBusy={isBusy} onClick={() => go('close', { upTo })} />}
        {can.has('handOver') && <Button disabled={isBusy} onClick={() => go('hand-over', { upTo })}>Non, fais-le toi</Button>}
        {can.has('read') && <Button disabled={isBusy} onClick={() => go('read', { upTo })}>Marquer lu</Button>}
        {can.has('undo') && <Button disabled={isBusy} onClick={() => go('undo')}>Annuler « C'est fait »</Button>}
        {can.has('putOff') && (isAway
          ? <Button disabled={isBusy} onClick={() => go('put-off', { until: null, upTo })}>La reprendre maintenant</Button>
          : <Later today={today} due={task.due} isBusy={isBusy} onPick={until => go('put-off', { until, upTo })} />)}
        {others.length > 0 && <Button variant="ghost" aria-expanded={isMore} onClick={() => setIsMore(!isMore)}>Autre chose</Button>}
      </div>
      {isMore && <ul className="flex flex-col rounded-xl border border-line px-3">{others.map(one => (
        <li key={one.said} className="border-b border-hair last:border-0"><button type="button" disabled={isBusy} onClick={one.go} className="min-h-11 w-full text-left text-sm font-semibold hover:underline">{one.said}</button></li>
      ))}</ul>}
    </div>
  )
}

/** Écrire dans la tâche : répondre, laisser un mot ou rouvrir. Ce qui est tapé reste sur l'appareil jusqu'à l'envoi, et survit à un refus. */
export function TaskWrite({ task, act }: Omit<Given, 'today'>) {
  const key = `yah:tache:${PLACE}:${task.id}`, [text, setText] = useState(() => sessionStorage.getItem(key) ?? ''), [isNote, setIsNote] = useState(false)
  useEffect(() => { if (text) sessionStorage.setItem(key, text); else sessionStorage.removeItem(key) }, [key, text])
  const can = new Set(task.can), canBoth = can.has('answer') && can.has('message')
  const way = can.has('reopen') ? 'reopen' : can.has('answer') && !isNote ? 'answer' : can.has('message') ? 'message' : null
  if (!way) return null
  const other = nameOf(task.assignee === 'personne' ? task.partner ?? task.author : task.assignee ?? task.author)
  const [label, hint] = {
    answer: [`Répondre à ${other}`, answerSaid(task)],
    message: [`Écrire à ${other}`, task.status === 'ouverte' ? 'La tâche reste ouverte.' : `${other} reçoit ton message.`],
    reopen: ['Rouvrir avec un mot', task.assignee === 'personne' ? 'Ta réponse est remplacée par celle-ci.' : `${other} reprend la tâche.`],
  }[way] as [string, string]
  const send = () => {
    if (!text.trim() || act.isPending) return
    act.mutate({ to: { answer: 'answer', message: 'messages', reopen: 'reopen' }[way], text, upTo: task.upTo }, { onSuccess: () => setText(now => (now === text ? '' : now)) })
  }
  return (
    <form className="shrink-0 border-t border-line px-4 pt-2.5 pb-[max(0.75rem,env(safe-area-inset-bottom))] lg:px-7" onSubmit={event => { event.preventDefault(); send() }}>
      {task.guest && <p className="mb-1.5 text-[13px]"><b>{task.guest}</b> lira ce que tu écris ici.</p>}
      <div className="flex max-w-3xl items-end gap-2">
        <textarea rows={1} value={text} onChange={event => setText(event.target.value)} aria-label={label} aria-describedby="write-hint" placeholder={label}
          onKeyDown={event => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); send() } }}
          className="field-sizing-content max-h-40 min-h-[46px] min-w-0 flex-1 resize-none rounded-[23px] border border-edge bg-desk px-4 py-3 text-base leading-snug" />
        <Button type="submit" variant="primary" className="min-h-[46px]" disabled={act.isPending || !text.trim()}>{way === 'reopen' ? 'Rouvrir' : 'Envoyer'}</Button>
      </div>
      <p id="write-hint" className="flex flex-wrap items-center gap-x-3 text-[13px] text-mute">
        <span>{hint}</span>
        {canBoth && <button type="button" onClick={() => setIsNote(!isNote)} className="min-h-9 font-semibold hover:underline">{isNote ? 'Plutôt répondre' : 'Plutôt un mot, sans la finir'}</button>}
      </p>
    </form>
  )
}
