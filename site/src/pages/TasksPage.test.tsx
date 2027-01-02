import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { WholeTask } from '@/lib/tasks'
import { forgetSent } from '@/components/task/Resume'
import { TasksPage } from './TasksPage'

const base: WholeTask = {
  id: 1204, subject: 'Ouvrir les ventes jeudi ?', kind: 'demande', status: 'ouverte', author: 'boutique chef', assignee: 'personne', partner: null, responsible: null, delegate: null, group: 'boutique',
  column: 'now', urgency: 'low', starred: false, blocking: false, blocks: 0, priority: null, due: null, returnsOn: null, waitingFor: null, owner: null, isTyped: false, whole: null, stepsClosed: 0,
  stepsTotal: 0, result: null, excerpt: null, at: 0, changedAt: 0, closedAt: null, can: ['answer', 'message', 'close', 'putOff'], version: 3, upTo: 1210, ref: null, reminders: [], options: ['Oui, jeudi', 'Attendre'], turnId: 1204,
  messages: [{ id: 1204, author: 'boutique chef', gesture: '', to: [], text: 'Tout est prêt.', at: 0 }], steps: [], guest: null, openedTo: [], stoppedSince: null,
}
let held: WholeTask, sent: { path: string; body: unknown }[], refusal: { status: number; detail: string } | null

beforeEach(() => {
  held = base; sent = []; refusal = null
  sessionStorage.clear()
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const say = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
    if (init.method === 'POST') {
      sent.push({ path, body: JSON.parse(String(init.body)) })
      return refusal ? say({ detail: refusal.detail }, refusal.status) : say(held)
    }
    if (path.startsWith('/api/tasks?')) return say({ tasks: [held], next: null })
    if (path.startsWith('/api/tasks/')) return say(held)
    return say({ person: 'Camille', waiting: 1, hasAccount: false, projects: [], strays: [] })
  })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const show = (at = '/taches/1204') => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[at]}><Routes><Route path="/taches/:number?" element={<TasksPage />} /></Routes></MemoryRouter>
  </QueryClientProvider>,
)

test("une réponse proposée part d'un appui, jusqu'au dernier message montré", async () => {
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Oui, jeudi' }))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/tasks/1204/answer', body: { choice: 0, upTo: 1210 } }]))
})

test('seuls les gestes permis se montrent', async () => {
  held = { ...base, assignee: 'boutique dev', options: [], can: ['message'] }
  show()
  await screen.findByRole('textbox', { name: 'Écrire à boutique dev' })
  for (const name of ["C'est fait", 'Plus tard', 'Autre chose', 'Ajouter une étape', 'Confier à un autre agent']) expect(screen.queryByRole('button', { name })).toBeNull()
})

test("refusé parce qu'un message est arrivé, ce qui est tapé reste, et la raison se lit", async () => {
  refusal = { status: 409, detail: 'un message est arrivé depuis' }
  show()
  const field = await screen.findByRole<HTMLTextAreaElement>('textbox', { name: 'Répondre à boutique chef' })
  fireEvent.change(field, { target: { value: 'Oui, à 10 h.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
  expect((await screen.findByRole('alert')).textContent).toContain('un message est arrivé depuis')
  expect(field.value).toBe('Oui, à 10 h.')
})

test('un mot ne la finit pas', async () => {
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Plutôt un mot, sans la finir' }))
  fireEvent.change(screen.getByRole('textbox', { name: 'Écrire à boutique chef' }), { target: { value: 'Je regarde.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/tasks/1204/messages', body: { text: 'Je regarde.', upTo: 1210 } }]))
})

test("une personne extérieure qui lira se nomme avant l'envoi", async () => {
  held = { ...base, guest: 'Lou' }
  show()
  expect((await screen.findByText(/lira ce que tu écris ici/)).textContent).toContain('Lou')
})

test('relancer part d\'un clic, depuis la liste, et ne part pas deux fois', async () => {
  forgetSent()
  held = { ...base, id: 1300, assignee: 'boutique dev', options: [], can: ['resume'] }
  show('/taches')
  const button = await screen.findByRole<HTMLButtonElement>('button', { name: /^Relancer/ })
  fireEvent.click(button)
  await waitFor(() => expect(button.textContent).toBe('Relancé'))
  fireEvent.click(button)
  expect(sent).toEqual([{ path: '/api/tasks/1300/resume', body: {} }])
})

test('un refus se lit à côté, et le bouton revient', async () => {
  forgetSent()
  held = { ...base, id: 1301, assignee: 'boutique dev', options: [], can: ['resume'] }
  refusal = { status: 409, detail: 'ses agents sont en pause' }
  show('/taches')
  const button = await screen.findByRole<HTMLButtonElement>('button', { name: /^Relancer/ })
  fireEvent.click(button)
  expect((await screen.findByRole('alert')).textContent).toContain('ses agents sont en pause')
  expect(button.disabled).toBe(false)
})

test("à son tour, le mot qui le lui donne et les réponses passent avant l'échange, replié du plus récent au plus ancien", async () => {
  const said = (id: number, text: string) => ({ id, author: 'boutique chef', gesture: '', to: [], text, at: 0 })
  held = { ...base, turnId: 1209, messages: [said(1204, 'Première demande.'), said(1207, 'Une précision.'), said(1209, 'Choisis le jour.')] }
  show()
  const asked = await screen.findByRole('list', { name: "Ce qui t'est demandé" })
  expect(asked.textContent).toContain('Choisis le jour.')
  expect(asked.compareDocumentPosition(screen.getByRole('button', { name: 'Oui, jeudi' })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(screen.queryByText('Une précision.')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: "L'échange d'avant · 2 messages" }))
  expect([...screen.getByRole('list', { name: "L'échange d'avant" }).querySelectorAll('p')].map(one => one.textContent)).toEqual(['Une précision.', 'Première demande.'])
})

test('une tâche confiée se rend d’un bouton, et « Plus tard » range au jour touché', async () => {
  held = { ...base, options: [], can: ['answer', 'done', 'close', 'handOver', 'putOff'] }
  show()
  fireEvent.click(await screen.findByRole('button', { name: 'Plus tard' }))
  expect(screen.queryByRole('button', { name: 'Répondre' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Autre chose' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /^Plus la peine/ }))
  await waitFor(() => expect(sent).toHaveLength(1))
  fireEvent.click(screen.getByRole('button', { name: 'Demain' }))
  fireEvent.click(screen.getByRole('button', { name: 'Non, fais-le toi' }))
  await waitFor(() => expect(sent.map(one => one.path)).toEqual(['/api/tasks/1204/close', '/api/tasks/1204/put-off', '/api/tasks/1204/hand-over']))
})
