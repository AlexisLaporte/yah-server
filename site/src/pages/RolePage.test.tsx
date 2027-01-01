import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { queries, type RolePage as Page } from '@/api/queries'
import { RolePage } from './RolePage'

const task = (id: number, subject: string) => ({ id, subject, urgency: 'low' as const, starred: false, priority: null, due: null, steps: [], whole: null })
const page: Page = {
  role: { name: 'jardin semis', manager: null, longName: 'Responsable des semis', leads: null, helps: null, state: 'idle', isKnown: true, since: null, machine: 'serveur', sessions: [], current: task(7, 'Relever la température'),
    restingSince: 1, waitsOn: [], asks: 0, blocking: 0, counts: { news: 1, infos: 1, now: 2, later: 0, waiting: 1 }, canOpen: false, cannotOpen: null, opening: null, startup: null },
  project: 'jardin', questions: [], later: [], now: [task(7, 'Relever la température'), task(8, 'Semer les courges')],
  stopped: [{ id: 7, subject: 'Relever la température', role: 'jardin semis', group: 'jardin', since: 1, due: null, isUrgent: false }],
  news: [], waiting: [{ id: 9, subject: 'Quelle variété ?', who: 'personne', said: null, at: 1 }], closed: [{ id: 5, subject: 'Trier les graines', who: 'jardin chef', said: 'Trois sachets.', at: 1 }],
}
afterEach(() => { cleanup(); queries.clear(); vi.unstubAllGlobals() })

test("arrêté, il se relance d'ici, et sa tâche n'est montrée qu'une fois", async () => {
  vi.stubGlobal('fetch', async (path: string) => path.startsWith('/api/roles') ? Response.json(page) : Response.json({ detail: 'x' }, { status: 503 }))
  render(<QueryClientProvider client={queries}><MemoryRouter initialEntries={['/equipe/jardin%20semis']}><Routes><Route path="/equipe/:role" element={<RolePage />} /></Routes></MemoryRouter></QueryClientProvider>)
  expect((await screen.findByRole('button', { name: /^Relancer/ })).textContent).toBe('Relancer')
  expect(screen.getAllByText('Relever la température')).toHaveLength(1)
  expect(screen.getByRole('heading', { name: /À faire/ }).textContent).toBe('À faire 1')
  expect(screen.getByRole('link', { name: /Quelle variété/ }).textContent).toContain('toi')
  expect(screen.getByText('Responsable des semis')).toBeDefined()
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('jardin semis')
  expect(screen.getByText('Trois sachets.')).toBeDefined()
  expect(screen.getByRole('link', { name: 'Tâches' }).getAttribute('aria-current')).toBe('page')
})
