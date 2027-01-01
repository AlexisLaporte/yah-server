import { expect, test } from 'vitest'
import { factsOf, partsOf, type Task } from './tasks'

export const task = (given: Partial<Task> = {}): Task => ({
  id: 1204, subject: 'Corriger les frais de port', kind: 'demande', status: 'ouverte', author: 'boutique chef', assignee: 'boutique dev', partner: null, responsible: null, delegate: null,
  group: 'boutique', column: 'now', urgency: 'low', starred: false, blocking: false, blocks: 0, priority: null, due: null, returnsOn: null, waitingFor: null, owner: null, isTyped: false,
  whole: null, stepsClosed: 0, stepsTotal: 0, result: null, excerpt: null, at: 0, changedAt: 0, closedAt: null, can: [], ...given,
})
const said = (given: Partial<Task>) => factsOf(task(given), '2026-03-10').map(one => one.text)

test('les parties gardent l\'ordre reçu, et une partie vide ne se montre pas', () => {
  const parts = partsOf([task({ id: 1 }), task({ id: 2, column: 'later' }), task({ id: 3 }), task({ id: 4, column: null })], 'open')
  expect(parts.map(one => [one.title, one.tasks.map(it => it.id)])).toEqual([['Maintenant', [1, 3]], ['Plus tard', [2]], ["Attendent quelqu'un d'extérieur", [4]]])
})

test('ce qui presse se dit, et une tâche finie ne presse plus', () => {
  expect(said({ priority: 'P1', due: '2026-03-10', blocks: 2 })).toEqual(['boutique dev', 'boutique', 'urgent', "aujourd'hui", 'bloque 2 tâches'])
  expect(said({ priority: 'P1', due: '2026-03-10', status: 'faite' })).toEqual(['boutique dev', 'boutique'])
  expect(factsOf(task({ due: '2026-03-09' }), '2026-03-10').at(-1)).toMatchObject({ isLate: true })
})

test('une tâche à elle dit de qui elle vient', () => {
  expect(said({ assignee: 'personne' })[0]).toBe('de boutique chef')
})

test('une tâche à deux nomme les deux', () => {
  expect(said({ assignee: 'personne', partner: 'boutique dev' })[0]).toBe('toi, avec boutique dev')
})
