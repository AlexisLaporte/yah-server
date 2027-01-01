import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { SettingsPage } from './SettingsPage'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const rules = { noticeDays: 3, morning: 8, p1Reached: 'high', p1Undated: 'high', p2Reached: 'medium', p2Undated: 'medium', redStarred: true, redBlocking: true, redDue: true, restMinutes: 10, infoWakes: false, nudges: false, screenMinutes: 30 }

test('un réglage changé part avec la version lue', async () => {
  const sent: unknown[] = []
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    if (init.method === 'POST') sent.push({ path, body: JSON.parse(String(init.body)) })
    return new Response(JSON.stringify(path === '/api/team' ? { person: 'Camille', waiting: 0, hasAccount: false, archivedProjects: 0, strays: [], projects: [] } : { version: 4, rules, history: [], paused: null, pushKey: null }))
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><SettingsPage /></MemoryRouter></QueryClientProvider>)
  const save = await screen.findByRole<HTMLButtonElement>('button', { name: 'Enregistrer' })
  expect(save.disabled).toBe(true)
  fireEvent.click(screen.getByRole('checkbox', { name: /Relancer/ }))
  fireEvent.click(save)
  await waitFor(() => expect(sent).toEqual([{ path: '/api/settings', body: { version: 4, rules: { ...rules, nudges: true } } }]))
})
