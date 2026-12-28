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
  return day(iso).toLocaleDateString('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit' })
}

/** Ses choses à elle, par date ; puis ce qu'elle attend des autres, et ce qui vient de finir. */
export function sectionsOf({ todos, me, today, isOwner }: Pick<Todos, 'todos' | 'me' | 'today' | 'isOwner'>): { title: string; todos: Todo[] }[] {
  const open = todos.filter(it => it.status === 'ouverte'), mine = open.filter(it => it.assignee === me)
  const within = (from: number, to: number) => mine.filter(it => it.due && between(today, it.due) >= from && between(today, it.due) < to)
  return [
    { title: 'En retard', todos: within(-Infinity, 0) },
    { title: "Aujourd'hui", todos: within(0, 1) },
    { title: 'Dans les sept jours', todos: within(1, 8) },
    { title: 'Ensuite', todos: within(8, Infinity) },
    { title: 'Sans date', todos: mine.filter(it => !it.due) },
    { title: "J'attends", todos: [...open.filter(it => it.assignee !== me), ...(isOwner ? [] : todos.filter(it => it.status === 'proposee'))] },
    { title: 'Fini cette semaine', todos: todos.filter(it => it.closedAt).sort((a, b) => b.closedAt! - a.closedAt!) },
  ]
}

/** Qui l'a demandée, ou qui s'en occupe, et où elle en est. */
export function stateText(todo: Todo, me: string, nameOf: (key: string | null) => string): { text: string; tone: string } {
  const mute = 'text-mute', owner = nameOf('personne')
  if (todo.status === 'proposee') return { text: `attend l'accord de ${owner}`, tone: 'text-wait' }
  if (todo.status === 'abandonnee') return { text: 'abandonnée', tone: mute }
  if (todo.status === 'faite') return { text: 'faite', tone: mute }
  if (!todo.assignee) return todo.isAnswered ? { text: me === 'personne' ? 'la session a répondu' : `la session a répondu à ${owner}`, tone: 'text-ok' } : { text: 'une session y travaille', tone: 'text-run' }
  if (todo.assignee !== me) return { text: `${nameOf(todo.assignee)} s'en occupe`, tone: mute }
  return { text: todo.author === me ? 'pour toi' : `demandé par ${nameOf(todo.author)}`, tone: mute }
}
