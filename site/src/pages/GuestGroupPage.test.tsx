import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { GuestGroupPage } from './GuestGroupPage'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const task = { id: 7, version: 3, title: 'Choisir le transporteur', hidden: null, status: 'ouverte', isLater: false, isUrgent: false, due: null, carrier: 'boutique infra', isAgent: true, partner: 'boutique infra',
  author: 'boutique infra', isMine: true, isShared: true, isAsked: false, options: ['Le moins cher'], text: 'Deux devis.', result: null, messages: [], can: ['ecrire', 'faite', 'abandonnee'] }
const typed = { ...task, id: 8, title: 'Une demande de Camille', hidden: 'personne', isMine: false, isShared: false, options: [], text: null, author: null, can: [] }
const group = { account: 2, owner: 'Camille', group: 'boutique', color: null, place: 'intervenant', canWrite: true, agents: [], brief: null, current: null, tasks: [task, typed] }

let current = group
function show(client = new QueryClient()) {
  current = group
  const sent: unknown[] = []
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    if (init.method === 'POST') sent.push({ path, body: JSON.parse(String(init.body)) })
    return new Response(JSON.stringify(path === '/api/compte' ? { name: 'Lou', hasSpace: false, assistantAddress: null, assistants: [], mail: null } : current))
  })
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/groupes/chez?c=2&g=boutique']}><GuestGroupPage /></MemoryRouter></QueryClientProvider>)
  return sent
}

test('une réponse proposée part avec la version lue, dans le groupe', async () => {
  const sent = show()
  fireEvent.click(await screen.findByRole('button', { name: 'Le moins cher' }))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/chez/geste', body: { account: 2, group: 'boutique', id: 7, gesture: 'ecrire', text: 'Le moins cher', version: 3 } }]))
})

test("ce qu'elle ne lit pas se dit, et sans geste permis aucun n'est montré", async () => {
  show()
  fireEvent.click(await screen.findByRole('button', { name: /Une demande de Camille/ }))
  const closed = screen.getByRole('region', { name: 'Une demande de Camille' })
  expect(closed.textContent).toContain("Camille l'a écrite à un agent")
  expect(closed.querySelectorAll('textarea, button')).toHaveLength(1)
  expect(screen.queryByRole('navigation', { name: 'Pages' })).toBeNull()
})

test("un agent rend le tour pendant qu'elle écrit : son texte reste, et ne part qu'après relecture", async () => {
  const client = new QueryClient()
  show(client)
  const field = await screen.findByRole<HTMLTextAreaElement>('textbox', { name: /Ta réponse/ })
  fireEvent.change(field, { target: { value: 'Le premier' } })
  current = { ...group, tasks: [{ ...task, version: 4, isMine: false }, typed] }
  await client.invalidateQueries({ queryKey: ['guest'] })
  expect(await screen.findByText(/La tâche a changé/)).toBeTruthy()
  expect(screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Un mot, ou ce qui est fait' }).value).toBe('Le premier')
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Répondre' }).disabled).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: "J'ai lu, garder le mien" }))
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Répondre' }).disabled).toBe(false)
})
