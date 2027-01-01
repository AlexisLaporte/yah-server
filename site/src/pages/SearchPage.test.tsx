import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { SearchPage } from './SearchPage'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('ce qui est trouvé mène où il se lit', async () => {
  const found = { open: [], hasMoreOpen: false, closed: [], hasMoreClosed: false, agents: [{ name: 'jardin semis', longName: null, group: 'jardin', isActive: true }], groups: ['jardin'],
    texts: [{ group: 'jardin', kind: 'brief', name: 'brief', excerpt: '…les semis…' }] }
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  vi.stubGlobal('fetch', async (path: string) => Response.json(path.startsWith('/api/search') ? found : { person: 'Camille', waiting: 0, hasAccount: false, projects: [], strays: [] }))
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={['/recherche?q=semis']}><SearchPage /></MemoryRouter></QueryClientProvider>)
  expect((await screen.findByRole('link', { name: /^jardin semis/ })).getAttribute('href')).toBe('/equipe/jardin%20semis')
  expect(screen.getByRole('link', { name: /But et règles/ }).getAttribute('href')).toBe('/groupe/jardin?voir=but')
})
