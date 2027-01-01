import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import type { Members } from '@/api/members'
import { People } from './People'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const person = (account: number, name: string, isIn = false) => ({ account, name, link: account, tasks: [], groups: isIn ? [{ group: 'boutique', place: 'intervenant' as const, since: '2026-03-01' }] : [] })
const found = (members: Members['members']): Members => ({ members, groups: ['boutique'], places: [], roles: { active: 0, private: 0 }, invited: [] })

test('seules partent les personnes que le bouton nomme', async () => {
  const sent: unknown[] = []
  vi.stubGlobal('fetch', async (_: string, init: RequestInit) => { sent.push(JSON.parse(String(init.body))); return new Response(JSON.stringify(found([]))) })
  const client = new QueryClient()
  const shown = (members: Members['members']) => <QueryClientProvider client={client}><MemoryRouter><People found={found(members)} group="boutique" me="Camille" today="2026-03-02" /></MemoryRouter></QueryClientProvider>
  const { rerender } = render(shown([person(7, 'Lou'), person(8, 'Sam')]))
  fireEvent.click(screen.getByRole('button', { name: "Faire entrer quelqu'un" }))
  fireEvent.click(screen.getByRole('checkbox', { name: 'Lou' }))
  fireEvent.click(screen.getByRole('checkbox', { name: 'Sam' }))
  fireEvent.change(screen.getByRole('combobox', { name: /À quelle place/ }), { target: { value: 'observateur' } })
  // Lou entre par ailleurs pendant que le formulaire est ouvert.
  rerender(shown([person(7, 'Lou', true), person(8, 'Sam')]))
  fireEvent.click(screen.getByRole('button', { name: 'Faire entrer Sam' }))
  await waitFor(() => expect(sent).toEqual([{ accounts: [8], group: 'boutique', place: 'observateur' }]))
})

test("éteintes, rien des invitations ne se montre", () => {
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><People found={{ ...found([]), invited: [{ id: 3, group: 'boutique', address: 'lou@exemple.fr', expiresAt: '2026-03-09' }] }} group="boutique" me="Camille" today="2026-03-02" /></MemoryRouter></QueryClientProvider>)
  expect(screen.queryByRole('button', { name: 'Inviter par e-mail' })).toBeNull()
  expect(screen.queryByText('lou@exemple.fr')).toBeNull()
})

test("on invite par e-mail sans être lié à personne, et le lien ne se garde nulle part", async () => {
  const sent: { path: string; body: unknown }[] = []
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => { sent.push({ path, body: JSON.parse(String(init.body)) }); return Response.json({ ...found([]), link: 'https://exemple.fr/invitation#secret', until: '2026-03-09' }) })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><People found={{ ...found([]), canInvite: true }} group="boutique" me="Camille" today="2026-03-02" /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(screen.getByRole('button', { name: 'Inviter par e-mail' }))
  fireEvent.change(screen.getByRole('textbox', { name: /adresse e-mail/ }), { target: { value: 'lou@exemple.fr' } })
  expect(screen.getByText(/comme intervenant/)).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'Inviter' }))
  expect(await screen.findByText('https://exemple.fr/invitation#secret')).toBeDefined()
  expect(sent).toEqual([{ path: '/api/membres/inviter', body: { group: 'boutique', address: 'lou@exemple.fr' } }])
  expect(JSON.stringify(sessionStorage)).not.toContain('secret')
  expect(sessionStorage.length).toBe(0)
})
