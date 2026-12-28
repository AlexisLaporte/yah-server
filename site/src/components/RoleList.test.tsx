import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test } from 'vitest'
import type { Role, Team } from '@/api/queries'
import { RoleList } from './RoleList'

afterEach(() => { cleanup(); localStorage.clear() })

const role = (name: string, manager: string | null, state: Role['state'] = 'idle'): Role => ({
  name, manager, state, isKnown: true, since: null, machine: 'serveur', sessions: [], current: null, restingSince: null,
  waitsOn: [], asks: 0, blocking: 0, counts: { news: 0, now: 0, later: 0, waiting: 0 },
})
const team: Team = {
  person: 'Camille', awaiting: [], priorities: [], strays: [], alone: [], machines: [], archivedProjects: 0,
  projects: [{ name: 'jardin', title: 'jardin', roles: [role('chef', null), role('serre', 'chef'), role('semis', 'serre', 'working'), role('verger', 'serre', 'closed')] }],
}
const show = () => render(<MemoryRouter><RoleList team={team} /></MemoryRouter>)

test("l'organigramme est déplié ; un projet se replie, et le reste", () => {
  show()
  expect(screen.getAllByText('semis')[0]!.getAttribute('href')).toBe('/equipe/semis')
  expect(screen.getByText('au travail', { selector: 'span.font-semibold.text-run:not(:has(*))' })).toBeTruthy()
  expect(screen.getByText('verger').getAttribute('href')).toBe('/equipe/verger')
  fireEvent.click(screen.getByRole('button', { name: 'Rôles de jardin' }))
  expect(screen.queryByText('semis')).toBeNull()
  cleanup()
  show()
  expect(screen.queryByText('semis')).toBeNull()
})

test('un filtre ignore le repli et dit sous qui est le rôle', () => {
  localStorage.setItem('yah.projets-replies', '["jardin"]')
  show()
  fireEvent.click(screen.getByRole('button', { name: 'Au travail 1' }))
  expect(screen.getAllByText('semis').length).toBeGreaterThan(0)
  expect(screen.queryByText('chef')).toBeNull()
  expect(screen.getAllByText('sous serre').length).toBeGreaterThan(0)
})
