import { QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { queries, type Role, type RolePage, type Session, type Team } from '@/api/queries'
import { ConversationPage } from './ConversationPage'

const session: Session = { sid: 's1', machine: 'serveur', name: 'atelier cto', state: 'idle', since: 0, hasScreen: false, link: null }
const role: Role = {
  name: 'atelier cto', isKnown: true, manager: null, longName: null, leads: null, helps: null, state: 'idle', since: null, machine: 'serveur', sessions: [session], current: null, restingSince: null,
  waitsOn: [], asks: 0, blocking: 0, counts: { news: 0, infos: 0, now: 0, later: 0, waiting: 0 }, canOpen: false, cannotOpen: null, opening: null, startup: null,
}
const page: RolePage = { role, project: 'atelier', now: [], later: [], questions: [], stopped: [], news: [], waiting: [], closed: [] }
const team: Team = { alone: [], archivedProjects: 0, hasAccount: false, waiting: 0, awaiting: [], machines: [], person: 'Zoé', priorities: [], projects: [], strays: [] }
/** Le flux de yah : la page l'ouvre, l'essai y dit ce qu'il veut. */
class Flow extends EventTarget {
  static CLOSED = 2
  static all: Flow[] = []
  readyState = 1
  constructor(readonly url: string) { super(); Flow.all.push(this) }
  close() { this.readyState = 2 }
}
const say = (name: string, data: unknown) => act(async () => {
  for (const one of Flow.all.filter(each => each.url === '/api/sessions/s1/talk')) one.dispatchEvent(new MessageEvent(name, { data: JSON.stringify(data) }))
})

beforeEach(() => {
  vi.useFakeTimers()
  Element.prototype.scrollIntoView = () => {}
  Flow.all = []
  vi.stubGlobal('EventSource', Flow)
  vi.stubGlobal('fetch', async (path: string) => {
    if (path.startsWith('/api/roles/')) return Response.json(page)
    return Response.json(team)
  })
})
afterEach(() => { cleanup(); queries.clear(); vi.useRealTimers(); vi.unstubAllGlobals() })

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
function open() {
  const router = createMemoryRouter([{ path: '/conversation/:role', element: <ConversationPage /> }], { initialEntries: ['/conversation/atelier%20cto'] })
  render(<QueryClientProvider client={queries}><RouterProvider router={router} /></QueryClientProvider>)
}

test("la conversation s'affiche dès qu'elle arrive, et reste pendant une coupure", async () => {
  open()
  await pass(100)
  await say('talk', { turns: [{ who: 'session', text: 'Bonjour', at: 1 }] })
  expect(screen.getByText('Bonjour')).toBeTruthy()
  await say('absent', { why: 'wait' })
  expect(screen.getByText('Bonjour')).toBeTruthy()
})

test("un refus de la machine se dit tout de suite", async () => {
  open()
  await pass(100)
  await say('absent', { why: 'setting' })
  expect(screen.getByText(/ne sont pas activées sur serveur pour le groupe « atelier »/)).toBeTruthy()
})

test("une machine qui n'envoie rien : la page dit pourquoi, mène à l'écran, et laisse écrire", async () => {
  role.sessions = [{ ...session, hasScreen: true }]
  open()
  await pass(1000)
  expect(screen.getByText(/J'attends la conversation/)).toBeTruthy()
  await pass(16000)
  expect(screen.getByText(/n'envoie pas la conversation.*groupe « atelier »/)).toBeTruthy()
  expect(screen.getByText(/Voir l'écran en direct/).getAttribute('href')).toBe('/ecran/s1')
  expect(screen.getByRole('textbox')).toBeTruthy()
})
