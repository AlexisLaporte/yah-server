import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { queries, type Role, type Team } from '@/api/queries'
import { AgentPanes } from '@/components/agent/AgentPanes'
import { TeamPage } from './TeamPage'

const role = (name: string, asks = 0): Role => ({
  name, manager: null, longName: null, leads: null, helps: null, state: 'idle', isKnown: true, since: null, machine: 'serveur', sessions: [], current: null, restingSince: null,
  waitsOn: [], asks, blocking: 0, counts: { news: 0, infos: 0, now: 0, later: 0, waiting: 0 }, canOpen: false, cannotOpen: null, opening: null, startup: null,
})
const team: Team = {
  person: 'Camille', awaiting: [], priorities: [], strays: [], alone: [], archivedProjects: 2, hasAccount: false, waiting: 1,
  machines: [{ name: 'serveur', isMute: false, publishedAt: 0, mod: null, open: 1 }],
  projects: [{ name: 'jardin', title: 'jardin', color: 'violet', about: 'Un potager pour le printemps.', tasks: 3, stopped: 1, roles: [role('jardin chef', 2), role('jardin semis')] }],
}
afterEach(() => { cleanup(); queries.clear(); vi.unstubAllGlobals(); delete document.documentElement.dataset.screens })

test('une carte par groupe dit ce qui presse ; tous les agents sont à un geste', async () => {
  vi.stubGlobal('fetch', async () => Response.json(team))
  render(<QueryClientProvider client={queries}><MemoryRouter><TeamPage /></MemoryRouter></QueryClientProvider>)
  const card = await screen.findByRole('link', { name: /potager/ })
  expect(card.getAttribute('href')).toBe('/projet/jardin')
  expect(card.querySelector('b')!.getAttribute('style')).toContain('--g-violet')
  for (const said of ['2 choses pour toi', '1 sans activité', '3 tâches', 'jardin semis']) expect(card.textContent).toContain(said)
  expect(screen.getByRole('link', { name: 'Groupes archivés · 2' }).getAttribute('href')).toBe('/archives')
  expect(screen.queryByPlaceholderText('Aller à un agent')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Tous les agents' }))
  expect(screen.getByPlaceholderText('Aller à un agent')).toBeDefined()
  expect(screen.getByRole('link', { name: 'Réglages' }).getAttribute('href')).toBe('/reglages')
})

test('avec le menu de côté, les machines et les réglages restent sous la liste, un agent ouvert', async () => {
  document.documentElement.dataset.screens = 'new suite end side'
  vi.stubGlobal('fetch', async () => Response.json(team))
  render(<QueryClientProvider client={queries}><MemoryRouter><AgentPanes current="jardin semis">Ses tâches</AgentPanes></MemoryRouter></QueryClientProvider>)
  expect(await screen.findByRole('heading', { name: 'Machines' })).toBeDefined()
  expect(screen.getByRole('link', { name: 'Réglages' }).getAttribute('href')).toBe('/reglages')
  expect(screen.getByRole('link', { name: /jardin semis/ }).getAttribute('aria-current')).toBe('true')
})
