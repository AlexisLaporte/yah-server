import type { components } from '@/api/schema'
import { dayText } from './todos'

export type Task = components['schemas']['TaskSummary']
export type WholeTask = components['schemas']['WholeTask']
export type Gesture = Task['can'][number]
export type Which = 'open' | 'mine' | 'closed'

export const PERSON = 'personne'
/** Un nom, dit à la personne qui lit la page. */
export const nameOf = (name: string | null) => (name === PERSON ? 'toi' : name ?? 'une session sans rôle')
export const groupSaid = (group: string | null) => (group === '_' ? 'agents transverses' : group)

export type Part = { title: string; tasks: Task[]; isFolded?: boolean }

/** Les tâches ouvertes, par moment où elles se font ; l'ordre de yah est gardé dans chaque partie. */
export function partsOf(tasks: Task[], which: Which): Part[] {
  const at = (column: Task['column']) => tasks.filter(one => one.column === column)
  const parts: Part[] = which === 'closed' ? [{ title: 'Finies', tasks }] : [
    { title: which === 'mine' ? 'À faire' : 'Maintenant', tasks: at('now') },
    { title: 'À une date', tasks: at('dated') },
    { title: 'Plus tard', tasks: at('later'), isFolded: true },
    { title: "Attendent quelqu'un d'extérieur", tasks: at(null) },
  ]
  return parts.filter(one => one.tasks.length)
}

/** Ce qui se dit sous le sujet : qui la porte et où, puis ce qui presse. `isLate` : à montrer comme une alerte. `isInGroup` : la page dit déjà son groupe. */
export function factsOf(task: Task, today: string, isInGroup = false): { text: string; isLate?: boolean }[] {
  const who = task.partner && task.assignee ? `${nameOf(task.assignee)}, avec ${nameOf(task.partner)}`
    : task.assignee === PERSON ? `de ${nameOf(task.author)}` : nameOf(task.assignee ?? task.author)
  const facts: ({ text: string; isLate?: boolean } | false | null)[] = [
    { text: who }, !isInGroup && task.group !== null && { text: groupSaid(task.group)! },
    task.status === 'abandonnee' && { text: 'abandonnée' },
    ...(task.status === 'ouverte' ? [
      task.priority === 'P1' && { text: 'urgent', isLate: true },
      task.due !== null && { text: dayText(task.due, today), isLate: task.due <= today },
      !task.due && task.returnsOn !== null && { text: `revient ${dayText(task.returnsOn, today)}` },
      task.blocks > 0 && { text: `bloque ${task.blocks} tâche${task.blocks > 1 ? 's' : ''}` },
      task.stepsTotal > 0 && { text: `${task.stepsClosed} étape${task.stepsClosed > 1 ? 's' : ''} sur ${task.stepsTotal}` },
    ] : []),
  ]
  return facts.filter(one => !!one)
}

/** Ce que fera sa réponse : à deux, l'agent reprend la tâche ; seule, elle la finit. */
export const answerSaid = (task: WholeTask): string => {
  const who = nameOf(task.partner ?? task.author)
  return task.partner ? `${who} la reçoit et reprend la tâche.` : `${who} la reçoit, et la tâche est finie.`
}
