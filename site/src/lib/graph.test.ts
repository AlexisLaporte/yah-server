import { expect, test } from 'vitest'
import type { Role, Team } from '@/api/queries'
import { groupsOf, packed, unfolded } from './graph'

const role = (name: string, manager: string | null, state = 'idle') => ({ name, manager, state }) as Role
const team = (state: string) => ({
  projects: [{ name: 'boutique', title: 'boutique', color: null, roles: [role('chef', null, state), role('dev', 'chef'), role('essais', 'dev')] },
    { name: 'jardin', title: 'jardin', color: 'violet', roles: [role('a', 'b'), role('b', 'a')] }], strays: [],
}) as unknown as Team

test('chaque agent a sa place, même dans une boucle de chefs, et un état qui change ne la bouge pas', () => {
  const places = packed(groupsOf(team('idle'))).places
  expect([...places.keys()].sort()).toEqual(['a', 'b', 'chef', 'dev', 'essais'])
  expect(packed(groupsOf(team('waiting'))).places).toEqual(places)
})

test('déplié, chacun est à droite de son chef', () => {
  const places = unfolded(groupsOf(team('idle'))[0]!)
  expect(places.get('dev')!.x).toBeGreaterThan(places.get('chef')!.x)
  expect(places.get('essais')!.x).toBeGreaterThan(places.get('dev')!.x)
})
