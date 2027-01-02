import { expect, test } from 'vitest'
import type { Role } from '@/api/queries'
import { type Section, treeOf } from '@/lib/roles'
import { crewSaid, foldedOf, type Row } from './crews'

const role = (name: string, manager: string | null = null, given: Partial<Role> = {}): Role => ({
  name, manager, longName: null, leads: null, helps: null, state: 'idle', isKnown: true, since: null, machine: null, sessions: [], current: null, restingSince: null,
  waitsOn: [], asks: 0, blocking: 0, counts: { news: 0, infos: 0, now: 0, later: 0, waiting: 0 }, canOpen: false, cannotOpen: null, opening: null, startup: null, ...given,
})
const crew = (count: number, given: Record<number, Partial<Role>> = {}) => [
  role('verger chef'), ...Array.from({ length: count }, (_, at) => role(`verger ${at + 1}`, 'verger chef', given[at + 1])),
]
const section = (roles: Role[]): Section => ({ name: 'verger', title: 'verger', href: null, roles, ...treeOf(roles) })
const said = (rows: Row[]) => rows.map(one => ('crew' in one ? `[${crewSaid(one.crew).join(' · ')}]` : one.line.role.name))

test('jusqu’à 6 rôles, l’équipe reste telle quelle', () => {
  const roles = crew(6)
  expect(said(foldedOf(section(roles), roles, {}).rows)).toEqual(roles.map(one => one.name))
})

test('au-delà, une ligne ; ceux qui l’attendent restent dessous, même fermés', () => {
  const roles = crew(8, { 2: { state: 'working' }, 3: { asks: 1 }, 4: { state: 'closed', asks: 2 }, 5: { state: 'closed' } })
  const found = foldedOf(section(roles), roles, {})
  expect(said(found.rows)).toEqual(["[verger chef · 8 rôles · 1 au travail · 2 t'attendent]", 'verger 3', 'verger 4'])
  expect(found.closed).toEqual([])
})

test('un compte à zéro ne s’écrit pas, le chef compte parmi ceux qui l’attendent, et celui qu’on lit reste montré', () => {
  const roles = crew(7)
  roles[0] = role('verger chef', null, { asks: 1 })
  expect(said(foldedOf(section(roles), roles, {}, 'verger 2').rows)).toEqual(["[verger chef · 7 rôles · 1 t'attend]", 'verger chef', 'verger 2'])
})

test('dépliée d’un appui, elle montre son chef et tous les siens', () => {
  const roles = crew(7, { 1: { state: 'closed' } })
  const found = foldedOf(section(roles), roles, { 'verger chef': false })
  expect(said(found.rows)).toEqual(['[verger chef · 7 rôles]', 'verger chef', ...roles.slice(2).map(one => one.name)])
  expect(found.closed.map(one => one.name)).toEqual(['verger 1'])
})
