import { expect, test } from 'vitest'
import { dayText, isNewcomer, listsOf, stateText } from './todos'

type One = Parameters<typeof stateText>[0]
const one = (id: number, given: Partial<One>): One => ({ id, title: `n° ${id}`, byAssistant: false, author: 'lou', assignee: 'lou', due: null, status: 'ouverte', isAnswered: false, thread: null, unread: 0, messages: [], at: 0, closedAt: null, ...given })
const nameOf = (key: string | null) => (key === 'personne' ? 'Camille' : key ?? 'une session')
const told = (todos: One[], me = 'lou') => Object.values(listsOf({ todos, me, isOwner: me === 'personne' })).map(it => it.map(todo => todo.id))

test('ses tâches viennent la plus en retard d’abord, sans date à la fin', () => {
  const todos = [one(5, {}), one(3, { due: '2027-01-04' }), one(1, { due: '2026-12-27' }), one(6, { assignee: 'personne' }),
    one(7, { assignee: null, status: 'proposee' }), one(8, { status: 'faite', closedAt: 5 })]
  expect(told(todos)).toEqual([[1, 3, 5], [6, 7], [8]])
  // Une demande à valider est montrée à part, en tête.
  expect(told([one(7, { assignee: null, status: 'proposee' })], 'personne')).toEqual([[], [], []])
})

test("un membre sait où en est sa demande à une session, pas ce qu'elle a répondu", () => {
  const said = (given: Partial<One>, me = 'lou') => stateText(one(1, { assignee: null, ...given }), me, nameOf).text
  expect(said({ status: 'proposee' })).toBe("attend l'accord de Camille")
  expect(said({})).toBe('une session y travaille')
  expect(said({ isAnswered: true })).toBe('la session a répondu à Camille')
  expect(said({ isAnswered: true }, 'personne')).toBe('la session a répondu')
})

test('une date proche se dit en mots', () => {
  expect([dayText('2026-12-28', '2026-12-28'), dayText('2026-12-29', '2026-12-28'), dayText('2026-12-30', '2026-12-28'), dayText('2026-12-26', '2026-12-28')]).toEqual(["aujourd'hui", 'demain', 'mer. 30/12', 'en retard, 26/12'])
})

test("l'accueil d'un compte neuf s'efface dès qu'il y a un agent ou une chose à faire", () => {
  const fresh = { isOwner: true, hasProjects: true, roles: [], todos: [], awaiting: { asked: [], tasks: [], screens: [], stopped: [], toRead: [], putOff: [], readTo: 0, isPaused: false } }
  expect(isNewcomer(fresh)).toBe(true)
  expect(isNewcomer({ ...fresh, roles: ['jardin chef'] })).toBe(false)
  expect(isNewcomer({ ...fresh, todos: [one(1, {})] })).toBe(false)
  // Ni un membre, ni une installation à une seule personne, où les adresses de l'accueil n'existent pas.
  expect(isNewcomer({ ...fresh, isOwner: false })).toBe(false)
  expect(isNewcomer({ ...fresh, hasProjects: false })).toBe(false)
})
