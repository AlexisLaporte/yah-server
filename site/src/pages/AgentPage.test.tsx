import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Agent } from '@/api/agents'
import { AgentPage } from './AgentPage'

let agent: Agent, sent: { path: string; body: unknown }[], refusal: number | null
beforeEach(() => {
  agent = { name: 'atelier chef', longName: null, formerNames: [], isActive: false, isPrivate: false, version: 3, group: 'atelier', team: null, leads: null, helps: null, manager: null,
    card: { version: 2, by: 'personne', at: 0, text: 'Tient l’atelier.' }, versions: [], citing: [], archiveBlocked: null, can: ['write', 'reopen', 'archive'] }
  sent = []; refusal = null
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const say = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
    if (init.method === 'POST') {
      sent.push({ path, body: JSON.parse(String(init.body)) })
      return refusal ? say({ detail: 'ce texte a changé' }, refusal) : say(agent)
    }
    if (path === '/api/agents/choices') return say({ groups: ['atelier', '_'], teams: [] })
    if (path.startsWith('/api/agents/')) return say(agent)
    if (path === '/api/team') return say({ person: 'Camille', waiting: 0, hasAccount: true, archivedProjects: 0, strays: [], projects: [] })
    return say({ detail: 'aucun agent' }, 404)
  })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const show = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={['/equipe/atelier%20chef/fiche']}><Routes><Route path="/equipe/:role/fiche" element={<AgentPage />} /></Routes></MemoryRouter>
  </QueryClientProvider>,
)
const button = (name: string | RegExp) => screen.findByRole<HTMLButtonElement>('button', { name })

test('archivé, il se rouvre là où on le range', async () => {
  show()
  fireEvent.click(await button('Rouvrir là'))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/agents/atelier%20chef/place', body: { group: 'atelier', team: null, helps: null, version: 3 } }]))
})

test("une fiche changée entre-temps ne s'écrase pas, et le brouillon reste", async () => {
  show()
  fireEvent.click(await button('Modifier'))
  const field = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Texte de la fiche' })
  fireEvent.change(field, { target: { value: 'Mon texte.' } })
  refusal = 412
  agent = { ...agent, card: { version: 5, by: 'personne', at: 0, text: 'Le leur.' } }
  fireEvent.click(await button('Enregistrer'))
  await screen.findByText('Le leur.')
  expect(field.value).toBe('Mon texte.')
  refusal = null
  fireEvent.click(await button("J'ai lu, garder le mien"))
  fireEvent.click(await button('Enregistrer'))
  await waitFor(() => expect(sent.at(-1)).toEqual({ path: '/api/agents/atelier%20chef/card', body: { text: 'Mon texte.', version: 5 } }))
})

test('un agent placé sous lui garde son groupe, sa seconde équipe et sa version', async () => {
  agent = { ...agent, isActive: true, can: ['write', 'place'] }
  const other = { ...agent, name: 'jardin semis', group: 'jardin', helps: 'atelier', version: 9 }
  const fetched = globalThis.fetch
  vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
    if (path === '/api/team') return new Response(JSON.stringify({ person: 'Camille', waiting: 0, hasAccount: true, archivedProjects: 0, projects: [], strays: [{ name: 'jardin semis', manager: null }] }))
    if (path === '/api/agents/jardin%20semis') return new Response(JSON.stringify(other))
    return fetched(path, init)
  })
  show()
  fireEvent.change(await screen.findByRole('combobox', { name: 'Placer un agent sous lui' }), { target: { value: 'jardin semis' } })
  fireEvent.click(await button('Placer sous lui'))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/agents/jardin%20semis/place', body: { group: 'jardin', team: null, helps: 'atelier', version: 9, under: 'atelier chef' } }]))
})

test('rangé dans un groupe où une autre personne lit, elle est nommée avant le geste', async () => {
  const fetched = globalThis.fetch
  vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => (path === '/api/membres'
    ? new Response(JSON.stringify({ members: [{ account: 2, name: 'Lou', link: 1, groups: [{ group: 'atelier', place: 'observateur', since: '' }], tasks: [] }], groups: [], places: [], roles: { active: 0, private: 0 }, invited: [] }))
    : fetched(path, init)))
  show()
  expect(await screen.findByText(/Lou lira ce qu'il écrit/)).toBeTruthy()
})
