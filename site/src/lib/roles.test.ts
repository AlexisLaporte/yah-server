import { expect, test } from 'vitest'
import type { Role } from '@/api/queries'
import { deliverySaid, doorSaid, sectionsOf, waitsSaid } from './roles'
import { lasting } from './time'

const role = (name: string, given: Partial<Role> = {}): Role => ({
  name, isKnown: true, manager: null, longName: null, leads: null, helps: null, state: 'idle', since: null, machine: 'serveur', sessions: [], current: null, restingSince: null,
  waitsOn: [], asks: 0, blocking: 0, counts: { news: 0, infos: 0, now: 0, later: 0, waiting: 0 }, canOpen: false, cannotOpen: null, opening: null, startup: null, ...given,
})
const task = { id: 1412, subject: 'x', urgency: 'low', starred: false, priority: null, due: null } as const
const projects = [
  { name: 'atelier', title: 'atelier', color: null, about: '', tasks: 0, stopped: 0, roles: [role('atelier cto', { state: 'waiting' }), role('atelier ui', { state: 'working' }), role('atelier infra', { state: 'closed' })] },
  { name: 'jardin', title: 'jardin', color: null, about: '', tasks: 0, stopped: 0, roles: [role('jardin coo', { state: 'closed', asks: 1 })] },
]
const names = (...given: Parameters<typeof sectionsOf>) => sectionsOf(...given).map(one => [one.title, ...one.lines.map(each => each.role.name)])

test("l'état montré est celui que yah calcule", () => {
  // Une question laissée dans la boîte n'y change rien : elle se lit en tête de page.
  for (const state of ['waiting', 'working', 'idle', 'closed'] as const) {
    const one = role('jardin coo', { state, asks: 1, blocking: 1 }), group = [{ name: 'jardin', title: 'jardin', color: null, about: '', tasks: 0, stopped: 0, roles: [one] }]
    for (const filter of ['waiting', 'working', 'idle', 'closed'] as const) expect(names(group, [], filter)).toEqual(filter === state ? [['jardin', 'jardin coo']] : [])
    expect(sectionsOf(group, [], 'all')[0]!.closed.length).toBe(state === 'closed' ? 1 : 0)
  }
  expect(names(projects, [], 'closed')).toEqual([['atelier', 'atelier infra'], ['jardin', 'jardin coo']])
})

test('une recherche regarde tous les rôles, sans accent ni majuscule', () => {
  expect(names(projects, [role('Équipe é')], 'working', 'equipe')).toEqual([['Hors groupe', 'Équipe é']])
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
  const [one, empty] = sectionsOf([{ name: 'jardin', title: 'jardin', color: null, about: '', tasks: 0, stopped: 0, roles }, { name: 'neuf', title: 'neuf', color: null, about: '', tasks: 0, stopped: 0, roles: [] }], [], 'all')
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

test("où en est une ouverture, et ce qui l'empêche", () => {
  const said = (opening: Role['opening'], cannotOpen: string | null = null) => doorSaid(role('a', { state: 'closed', opening, cannotOpen }))
  expect(said(null)).toBe('')
  expect(said({ state: 'asked', at: 1, why: null })).toContain('va la voir')
  expect(said({ state: 'silent', at: 1, why: null })).toContain('5 minutes')
  expect(said({ state: 'refused', at: 1, why: 'memory' })).toBe("Pas ouvert : sa machine n'a plus assez de mémoire.")
  expect(said({ state: 'expired', at: 1, why: null }, '« a » est archivé')).toMatch(/^Pas ouvert.* Ne s'ouvre pas d'ici : « a » est archivé\.$/)
  const stopped = role('a', { state: 'closed', cannotOpen: 'x', startup: { machine: 'serveur', reason: 'screen', folder: null } })
  expect(doorSaid(stopped)).toBe('Sa session attend ta réponse à son écran, sur serveur.')
  expect(deliverySaid(stopped)).toContain('après ta réponse sur serveur')
})
