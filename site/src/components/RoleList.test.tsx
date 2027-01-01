import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { queries, type Role, type Team } from '@/api/queries'
import { RoleList } from './RoleList'

afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals() })

const role = (name: string, manager: string | null, state: Role['state'] = 'idle'): Role => ({
  name, manager, longName: null, leads: null, helps: null, state, isKnown: true, since: null, machine: 'serveur', sessions: [], current: null, restingSince: null,
  waitsOn: [], asks: 0, blocking: 0, counts: { news: 0, infos: 0, now: 0, later: 0, waiting: 0 }, canOpen: false, cannotOpen: null, opening: null, startup: null,
})
const team: Team = {
  person: 'Camille', awaiting: [], priorities: [], strays: [], alone: [], machines: [], archivedProjects: 0, hasAccount: false, waiting: 0,
  projects: [{ name: 'jardin', title: 'jardin', color: null, about: '', tasks: 0, stopped: 0, roles: [role('chef', null), role('serre', 'chef'), role('semis', 'serre', 'working'), role('verger', 'serre', 'closed')] }],
}
const withRoles = (roles: Role[]): Team => ({ ...team, projects: [{ ...team.projects[0]!, roles }] })
const show = (given = team) => render(<QueryClientProvider client={queries}><MemoryRouter><RoleList team={given} /></MemoryRouter></QueryClientProvider>)

test("l'organigramme est déplié ; un projet se replie, et le reste", () => {
  show()
  expect(screen.getAllByText('semis')[0]!.getAttribute('href')).toBe('/equipe/semis')
  expect(screen.getByText('au travail', { selector: 'span.font-semibold.text-run:not(:has(*))' })).toBeTruthy()
  expect(screen.getAllByText('verger')[0]!.getAttribute('href')).toBe('/equipe/verger')
  fireEvent.click(screen.getByRole('button', { name: 'Agents de jardin' }))
  expect(screen.queryByText('semis')).toBeNull()
  cleanup()
  show()
  expect(screen.queryByText('semis')).toBeNull()
})

test("une équipe a un nom, et un rôle peut intervenir dans une seconde", () => {
  const [first, second, third] = team.projects[0]!.roles
  show(withRoles([first!, { ...second!, leads: 'sous verre' }, { ...third!, helps: 'potager' }]))
  expect(screen.getAllByText('équipe sous verre').length).toBeGreaterThan(0)
  expect(screen.getAllByText('aussi dans potager').length).toBeGreaterThan(0)
})

test("un nom long s'ajoute au nom court, qui reste le lien", () => {
  show(withRoles([{ ...role('chef', null), longName: 'Directeur du jardin' }]))
  expect(screen.getAllByText('Directeur du jardin').length).toBeGreaterThan(0)
  expect(screen.getAllByText('chef')[0]!.getAttribute('href')).toBe('/equipe/chef')
})

test('un filtre ignore le repli et dit sous qui est le rôle', () => {
  localStorage.setItem('yah.projets-replies', '["jardin"]')
  show()
  fireEvent.click(screen.getByRole('button', { name: 'Au travail 1' }))
  expect(screen.getAllByText('semis').length).toBeGreaterThan(0)
  expect(screen.queryByText('chef')).toBeNull()
  expect(screen.getAllByText('sous serre').length).toBeGreaterThan(0)
})

test("un agent fermé s'ouvre d'un geste, et le refus de yah se lit tel quel", async () => {
  const asked: unknown[] = []
  vi.stubGlobal('fetch', async (path: string, given: RequestInit) => {
    asked.push([given.method, path, given.body])
    return Response.json({ detail: '10 ouvertures par heure au plus' }, { status: 429 })
  })
  show(withRoles([role('chef', null), { ...role('verger', 'chef', 'closed'), canOpen: true }, { ...role('ruche', 'chef', 'closed'), cannotOpen: '« serveur » ne répond pas' }]))
  expect(screen.getByText("Ne s'ouvre pas d'ici : « serveur » ne répond pas.")).toBeTruthy()
  expect(screen.getAllByRole('button', { name: /^Ouvrir/, hidden: true })).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: 'Ouvrir verger', hidden: true }))
  expect((await screen.findByRole('alert', { hidden: true })).textContent).toBe('10 ouvertures par heure au plus')
  expect(asked).toEqual([['POST', '/api/roles/verger/open', undefined]])
})

test("arrêté au démarrage, il attend la personne : jamais dit fermé", () => {
  const folder = '/data/a <b>'
  show(withRoles([role('chef', null), { ...role('verger', 'chef', 'closed'), startup: { machine: 'serveur', reason: 'trust', folder }, cannotOpen: 'x' }]))
  expect(screen.getByText(`Sa session attend ta réponse sur serveur : faire confiance au dossier ${folder} ?`)).toBeTruthy()
  expect(screen.queryByText(/fermé/, { selector: 'summary *' })).toBeNull()
  expect(screen.getByRole('button', { name: "T'attendent 1" })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /^Ouvrir/ })).toBeNull()
})
