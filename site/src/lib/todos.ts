import type { components } from '@/api/schema'

type Todos = components['schemas']['Todos']
type Todo = components['schemas']['Todo']

const day = (iso: string) => new Date(`${iso}T12:00:00`)
const between = (from: string, to: string) => Math.round((day(to).getTime() - day(from).getTime()) / 86_400_000)

/** « aujourd'hui », « demain », « mar. 30/12 ». */
export function dayText(iso: string, today?: string): string {
  const far = today ? between(today, iso) : undefined
  if (far === 0) return "aujourd'hui"
  if (far === 1) return 'demain'
  if (far !== undefined && far < 0) return `en retard, ${iso.slice(8)}/${iso.slice(5, 7)}`
  return day(iso).toLocaleDateString('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit' })
}

/** Le jour d'après, au plus tôt. */
export const nextDay = (iso: string): string => new Date(day(iso).getTime() + 86_400_000).toISOString().slice(0, 10)

/** Ses tâches, la plus en retard d'abord et sans date à la fin ; puis ce qu'elle attend des autres, et ce qui vient de finir. */
export function listsOf({ todos, me, isOwner }: Pick<Todos, 'todos' | 'me' | 'isOwner'>): { mine: Todo[]; expected: Todo[]; done: Todo[] } {
  const open = todos.filter(it => it.status === 'ouverte'), last = '9999'
  return {
    mine: open.filter(it => it.assignee === me).sort((a, b) => (a.due ?? last).localeCompare(b.due ?? last) || a.id - b.id),
    expected: [...open.filter(it => it.assignee !== me), ...(isOwner ? [] : todos.filter(it => it.status === 'proposee'))],
    done: todos.filter(it => it.closedAt).sort((a, b) => b.closedAt! - a.closedAt!),
  }
}

/** Qui l'a demandée, ou qui s'en occupe, et où elle en est. */
export function stateText(todo: Todo, me: string, nameOf: (key: string | null) => string): { text: string; tone: string } {
  const mute = 'text-mute', owner = nameOf('personne')
  if (todo.status === 'proposee') return { text: `attend l'accord de ${owner}`, tone: 'text-wait' }
  if (todo.status === 'abandonnee') return { text: 'abandonnée', tone: mute }
  if (todo.status === 'faite') return { text: 'faite', tone: mute }
  if (!todo.assignee) return todo.isAnswered ? { text: me === 'personne' ? 'la session a répondu' : `la session a répondu à ${owner}`, tone: 'text-ok' } : { text: 'une session y travaille', tone: 'text-run' }
  if (todo.assignee !== me) return { text: `${nameOf(todo.assignee)} s'en occupe`, tone: mute }
  return { text: todo.author === me ? (todo.byAssistant ? 'pour toi, ajouté par ton assistant' : 'pour toi') : `demandé par ${nameOf(todo.author)}`, tone: mute }
}

/** Un compte neuf sur le service en ligne : aucun agent, et rien de noté encore. */
export const isNewcomer = ({ isOwner, hasProjects, roles, todos, awaiting }: Pick<Todos, 'isOwner' | 'hasProjects' | 'roles' | 'todos' | 'awaiting'>): boolean =>
  isOwner && hasProjects && !roles.length && !todos.length && !awaiting.asked.length && !awaiting.tasks.length
