import { expect, test } from 'vitest'
import type { Role } from '@/api/queries'
import { deliverySaid, sectionsOf, waitsSaid } from './roles'
import { lasting } from './time'

const role = (name: string, given: Partial<Role> = {}): Role => ({
  name, isKnown: true, manager: null, state: 'idle', since: null, machine: 'serveur', sessions: [], current: null, restingSince: null,
  waitsOn: [], asks: 0, blocking: 0, counts: { news: 0, now: 0, later: 0, waiting: 0 }, ...given,
})
const task = { id: 1412, subject: 'x', urgency: 'low', starred: false, priority: null, due: null } as const
const projects = [
  { name: 'atelier', title: 'atelier', roles: [role('atelier cto', { state: 'waiting' }), role('atelier ui', { state: 'working' }), role('atelier infra', { state: 'closed' })] },
  { name: 'jardin', title: 'jardin', roles: [role('jardin coo', { state: 'closed', asks: 1 })] },
]
const names = (...given: Parameters<typeof sectionsOf>) => sectionsOf(...given).map(one => [one.title, ...one.lines.map(each => each.role.name)])

test('un filtre montre les rôles dans cet état ; une demande compte comme une question, même fermé', () => {
  expect(names(projects, [], 'waiting')).toEqual([['atelier', 'atelier cto'], ['jardin', 'jardin coo']])
  expect(names(projects, [], 'closed')).toEqual([['atelier', 'atelier infra']])
})

test('une recherche regarde tous les rôles, sans accent ni majuscule', () => {
  expect(names(projects, [role('Équipe é')], 'working', 'equipe')).toEqual([['Hors projet', 'Équipe é']])
  expect(names(projects, [], 'working', 'infra ate')).toEqual([['atelier', 'atelier infra']])
})

test('pourquoi une tâche n’avance pas : jamais pour un rôle au travail', () => {
  expect(waitsSaid(role('a', { current: task, waitsOn: ['ami', 'bob', 'chloé'] }))).toBe('attend ami, bob et 1 autre')
  expect(waitsSaid(role('a', { current: task, state: 'working', waitsOn: ['infra'] }))).toBe('')
  expect(waitsSaid(role('a', { waitsOn: ['infra'] }))).toBe('')
})

test("l'organigramme : chacun sous son manager, les fermés à part", () => {
  const roles = [role('chef', { manager: 'ailleurs' }), role('serre', { manager: 'chef', state: 'closed' }), role('ui', { manager: 'chef' }),
    role('semis', { manager: 'serre' }), role('verger', { manager: 'serre', state: 'closed' }), role('vieux', { manager: 'chef', state: 'closed' })]
  const [one, empty] = sectionsOf([{ name: 'jardin', title: 'jardin', roles }, { name: 'neuf', title: 'neuf', roles: [] }], [], 'all')
  // Un manager fermé reste montré tant que quelqu'un est ouvert sous lui.
  expect(one!.lines.map(each => [each.role.name, each.depth])).toEqual([['chef', 0], ['serre', 1], ['semis', 2], ['ui', 1]])
  expect(one!.closed.map(each => each.name)).toEqual(['verger', 'vieux'])
  expect(empty!.title).toBe('neuf')
})

test('ce que deviendra un message', () => {
  expect(deliverySaid(role('a', { state: 'closed' }))).toContain('rouvre sa session sur serveur')
  expect(deliverySaid(role('a', { state: 'working' }))).toContain('fin du tour')
})

test('depuis combien de temps', () => {
  expect([10_000, 25 * 60_000, 7 * 3600_000, 5 * 86400_000].map(ms => lasting(0, ms))).toEqual(["à l'instant", '25 min', '7 h', '5 j'])
})
