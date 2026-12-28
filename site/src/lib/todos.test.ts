import { expect, test } from 'vitest'
import { dayText, sectionsOf, stateText } from './todos'

type One = Parameters<typeof stateText>[0]
const one = (id: number, given: Partial<One>): One => ({ id, title: `n° ${id}`, author: 'lou', assignee: 'lou', due: null, status: 'ouverte', isAnswered: false, thread: null, unread: 0, messages: [], at: 0, closedAt: null, ...given })
const nameOf = (key: string | null) => (key === 'personne' ? 'Camille' : key ?? 'une session')
const told = (todos: One[], me = 'lou') => Object.fromEntries(sectionsOf({ todos, me, today: '2026-12-28', isOwner: me === 'personne' }).filter(it => it.todos.length).map(it => [it.title, it.todos.map(todo => todo.id)]))

test('chaque chose est rangée une fois, par date', () => {
  const todos = [one(1, { due: '2026-12-27' }), one(2, { due: '2026-12-28' }), one(3, { due: '2027-01-04' }), one(4, { due: '2027-01-05' }), one(5, {}),
    one(6, { assignee: 'personne' }), one(7, { assignee: null, status: 'proposee' }), one(8, { status: 'faite', closedAt: 5 })]
  expect(told(todos)).toEqual({ 'En retard': [1], "Aujourd'hui": [2], 'Dans les sept jours': [3], Ensuite: [4], 'Sans date': [5], "J'attends": [6, 7], 'Fini cette semaine': [8] })
  // Une demande à valider est montrée à part, en tête.
  expect(told([one(7, { assignee: null, status: 'proposee' })], 'personne')).toEqual({})
})

test("un membre sait où en est sa demande à une session, pas ce qu'elle a répondu", () => {
  const said = (given: Partial<One>, me = 'lou') => stateText(one(1, { assignee: null, ...given }), me, nameOf).text
  expect(said({ status: 'proposee' })).toBe("attend l'accord de Camille")
  expect(said({})).toBe('une session y travaille')
  expect(said({ isAnswered: true })).toBe('la session a répondu à Camille')
  expect(said({ isAnswered: true }, 'personne')).toBe('la session a répondu')
})

test('une date proche se dit en mots', () => {
  expect([dayText('2026-12-28', '2026-12-28'), dayText('2026-12-29', '2026-12-28'), dayText('2026-12-30', '2026-12-28')]).toEqual(["aujourd'hui", 'demain', 'mer. 30/12'])
})
