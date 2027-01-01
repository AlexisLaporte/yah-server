import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { queries } from '@/api/queries'
import { TeamPage } from './TeamPage'
import { TodoPage } from './TodoPage'

const todos = { me: 'personne', isOwner: true, hasProjects: true, today: '2026-12-29', people: [{ key: 'personne', name: 'Lou' }], todos: [], waiting: 0, awaiting: { asked: [], tasks: [], screens: [], stopped: [], toRead: [], putOff: [], readTo: 0, isPaused: false }, roles: [] }
const team = { alone: [], archivedProjects: 0, hasAccount: true, waiting: 0, awaiting: [], machines: [], person: 'Lou', priorities: [], projects: [], strays: [] }
const mare = { isOpen: true, linked: ['Camille'], entered: [{ group: 'jardin', owner: 'Camille', href: '/groupes/chez?c=1&g=jardin', tasks: [{ id: 3, title: 'Tailler la haie', due: '2026-12-29', isUrgent: false }] }] }

function open(page: React.ReactNode, entered: unknown, status = 200, given: unknown = todos) {
  const sent: [string, unknown][] = []
  vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
    if (init?.method === 'POST') sent.push([path, JSON.parse(init.body as string)])
    return path === '/api/groupes' ? Response.json(entered, { status }) : Response.json(path === '/api/todos' ? given : team)
  })
  render(<QueryClientProvider client={queries}><MemoryRouter>{page}</MemoryRouter></QueryClientProvider>)
  return sent
}
afterEach(() => { cleanup(); queries.clear(); vi.unstubAllGlobals() })

test.each([['Bonjour Lou', <TodoPage />], ['Groupes', <TeamPage />]])('entrée dans un groupe, « %s » y mène et ne l’accueille plus', async (title, page) => {
  open(page, mare)
  expect((await screen.findByRole('link', { name: /jardin.*chez Camille/ })).getAttribute('href')).toBe('/groupes/chez?c=1&g=jardin')
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(title)
  expect(screen.queryByText('Commencer')).toBeNull()
})

test.each([['« Pour moi »', <TodoPage />], ['« Groupes »', <TeamPage />]])('liée et dans aucun groupe, %s dit que le code a marché et qui doit agir', async (_, page) => {
  open(page, { isOpen: true, linked: ['Camille'], entered: [] })
  expect(await screen.findByText('Tu as bien rejoint Camille')).toBeDefined()
  expect(screen.getByText(/Tu n'as rien à faire/)).toBeDefined()
  expect(screen.queryByText('Bienvenue sur yah')).toBeNull()
  expect(screen.queryByText('Commencer')).toBeNull()
})

test('elle attend encore après avoir noté une chose, mais pas si elle a ses agents', async () => {
  const noted = { ...todos, roles: [], awaiting: { ...todos.awaiting, asked: busy.awaiting.asked } }, waiting = { isOpen: true, linked: ['Camille', 'Sam'], entered: [] }
  open(<TodoPage />, waiting, 200, noted)
  expect(await screen.findByText(/Camille ou Sam doit te faire entrer/)).toBeDefined()
  cleanup(); queries.clear()
  open(<TodoPage />, waiting, 200, { ...noted, roles: [{ name: 'boutique dev', group: 'boutique' }] })
  await screen.findByText('On ouvre jeudi ?')
  await vi.waitFor(() => expect(queries.getQueryData(['entered'])).toBeDefined())
  expect(screen.queryByText(/doit te faire entrer/)).toBeNull()
})

test('sans agents à elle, son groupe passe devant ses listes', async () => {
  open(<TodoPage />, mare)
  const group = await screen.findByRole('link', { name: /jardin.*chez Camille/ })
  expect(group.compareDocumentPosition(screen.getByRole('heading', { name: /À faire/ })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('sans groupe, un compte neuf est accueilli', async () => {
  open(<TodoPage />, { isOpen: false, linked: [], entered: [] })
  expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe('Bienvenue sur yah')
})

test('des groupes illisibles se disent, sans passer pour un compte neuf', async () => {
  open(<TodoPage />, { detail: 'yah est occupé : réessayer' }, 503)
  expect((await screen.findByRole('alert')).textContent).toContain('yah est occupé')
  expect(screen.queryByText('Bienvenue sur yah')).toBeNull()
})

test('une tâche reçue dans un groupe est parmi les siennes', async () => {
  open(<TodoPage />, mare)
  expect((await screen.findByRole('link', { name: /Tailler la haie/ })).getAttribute('href')).toBe('/groupes/chez?c=1&g=jardin')
  expect(screen.getByRole('link', { name: '1À faire' }).getAttribute('href')).toBe('#faire')
  expect(screen.getAllByRole('link', { name: /^Pour moi ?1$/ }).length).toBeGreaterThan(0)
})

const busy = { ...todos, waiting: 2, awaiting: {
  asked: [{ id: 8, subject: 'On ouvre jeudi ?', text: 'Tout est prêt.', options: ['Oui', 'Non'], blocking: true, upTo: 9, unseen: 0, role: 'boutique dev', group: 'boutique', since: 0, due: null, isUrgent: false, isShared: false, isHuman: false, isOwn: false, canHandOver: true }], tasks: [
    { id: 30, subject: 'Réunir les pièces', text: 'Deux papiers.', options: [], blocking: false, upTo: 31, unseen: 2, role: 'jardin chef', group: 'jardin', since: 0, due: null, isUrgent: false, isShared: true, isHuman: false, isOwn: false, canHandOver: true }], screens: [],
  stopped: [{ id: 12, subject: 'Corriger les prix', role: 'boutique infra', group: 'boutique', since: 0, due: null, isUrgent: false }],
  putOff: [], toRead: [{ id: 20, kind: 'info', subject: 'Relevé de la semaine', role: 'boutique dev', text: null, at: 0 }], readTo: 21 } }

test('une décision se prend sur place, un agent à l’arrêt se relance, et rien ne part sans un geste', async () => {
  const sent = open(<TodoPage />, { isOpen: false, linked: [], entered: [] }, 200, busy)
  fireEvent.click(await screen.findByRole('button', { name: 'Oui' }))
  await screen.findByRole('status')
  fireEvent.click(screen.getByRole('button', { name: /Relancer boutique infra/ }))
  await screen.findByText('Relancé')
  fireEvent.click(screen.getByRole('button', { name: 'Tout marquer lu' }))
  await vi.waitFor(() => expect(sent).toEqual([['/api/demands/8/answer', { upTo: 9, choice: 0 }], ['/api/demands/12/resume', {}], ['/api/news/read', { upTo: 21 }]]))
})

test('la pause se voit, et mène aux réglages', async () => {
  open(<TodoPage />, mare, 200, { ...todos, awaiting: { ...todos.awaiting, isPaused: true } })
  expect((await screen.findByRole('link', { name: 'Reprendre' })).getAttribute('href')).toBe('/reglages')
})

test('décisions, tâches et messages sont comptés à part, et la pastille en est la somme', async () => {
  open(<TodoPage />, { isOpen: false, linked: [], entered: [] }, 200, busy)
  for (const name of ['1À décider', '1À faire', '1Messages']) expect(await screen.findByRole('link', { name })).toBeDefined()
  expect(screen.getAllByRole('link', { name: /^Pour moi ?2$/ }).length).toBeGreaterThan(0)
})

test('une tâche se dit faite sans un mot, et se rouvre d’un geste', async () => {
  const sent = open(<TodoPage />, { isOpen: false, linked: [], entered: [] }, 200, busy)
  fireEvent.click(await screen.findByRole('button', { name: "C'est fait" }))
  expect((await screen.findByRole('status')).textContent).toContain('jardin chef le sait')
  fireEvent.click(screen.getByRole('button', { name: 'Annuler' }))
  await vi.waitFor(() => expect(screen.queryByRole('status')).toBeNull())
  expect(sent).toEqual([['/api/demands/30/done', { upTo: 31 }], ['/api/demands/30/undo', {}]])
})

test('répondre à une tâche à deux dit que l’agent la reprend', async () => {
  const sent = open(<TodoPage />, { isOpen: false, linked: [], entered: [] }, 200, busy)
  fireEvent.click(await screen.findByRole('button', { name: 'Répondre' }))
  fireEvent.change(screen.getByRole('textbox', { name: 'Ta réponse à jardin chef' }), { target: { value: 'Il en manque un' } })
  fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
  expect((await screen.findByRole('status')).textContent).toContain('qui reprend la tâche')
  expect(sent).toEqual([['/api/demands/30/answer', { upTo: 31, text: 'Il en manque un' }]])
})

test('ce qu’une réponse couvrirait sans être montré est annoncé, et mène à la tâche', async () => {
  open(<TodoPage />, { isOpen: false, linked: [], entered: [] }, 200, busy)
  const link = await screen.findByRole('link', { name: /2 messages d'avant, que tu n'as pas lus/ })
  expect(link.getAttribute('href')).toBe('/boite/30')
})

test('une tâche à deux montre les réponses proposées, et garde « C’est fait »', async () => {
  const [task] = busy.awaiting.tasks
  const sent = open(<TodoPage />, { isOpen: false, linked: [], entered: [] }, 200, { ...busy, awaiting: { ...busy.awaiting, tasks: [{ ...task, options: ['La bleue', 'La verte'] }] } })
  expect(await screen.findByRole('button', { name: "C'est fait" })).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'La verte' }))
  expect((await screen.findByRole('status')).textContent).toContain('qui reprend la tâche')
  expect(sent).toEqual([['/api/demands/30/answer', { upTo: 31, choice: 1 }]])
})

test('une tâche confiée se rend à son agent, d’un bouton', async () => {
  const sent = open(<TodoPage />, mare, 200, busy)
  fireEvent.click(await screen.findByRole('button', { name: 'Non, fais-le toi' }))
  await vi.waitFor(() => expect(sent).toEqual([['/api/tasks/30/hand-over', { upTo: 31 }]]))
  expect(await screen.findByText('Rendue à jardin chef, qui la fait seul.')).toBeDefined()
})

test('« Plus tard » ouvre les jours, et un appui range jusqu’au jour choisi', async () => {
  const [task] = busy.awaiting.tasks
  const sent = open(<TodoPage />, mare, 200, { ...busy, awaiting: { ...busy.awaiting, tasks: [{ ...task, due: '2027-01-05' }, { ...task, id: 32, subject: 'Rendre les livres' }], putOff: [{ id: 40, subject: 'Recevoir l’expert', role: 'maison chef', group: 'maison', returnsOn: '2027-01-13', due: '2027-01-13' }] } })
  expect((await screen.findByRole('link', { name: /Recevoir l’expert.*13\/01/ })).getAttribute('href')).toBe('/boite/40')
  const card = (name: string) => within(screen.getByRole('region', { name }))
  fireEvent.click(card(task!.subject).getByRole('button', { name: 'Plus tard' }))
  fireEvent.click(card(task!.subject).getByRole('button', { name: 'Le 5 janvier, jour prévu' }))
  fireEvent.click(card('Rendre les livres').getByRole('button', { name: 'Plus tard' }))
  fireEvent.click(card('Rendre les livres').getByRole('button', { name: 'Autre jour' }))
  fireEvent.click(card('Rendre les livres').getByRole('button', { name: 'Ranger jusque-là' }))
  await vi.waitFor(() => expect(sent).toEqual([['/api/tasks/30/put-off', { upTo: 31, until: '2027-01-05' }], ['/api/tasks/32/put-off', { upTo: 31, until: '2026-12-30' }]]))
})

test('un appui n’importe où sur une carte ouvre sa demande ; une réponse part sans l’ouvrir', async () => {
  const opened: (string | null)[] = []
  const watch = (event: Event) => { const link = (event.target as Element).closest('a'); if (link) { opened.push(link.getAttribute('href')); event.preventDefault() } }
  document.addEventListener('click', watch)
  open(<TodoPage />, mare, 200, busy)
  fireEvent.click(await screen.findByText('Tout est prêt.'))
  fireEvent.click(screen.getByRole('button', { name: 'Oui' }))
  expect(opened).toEqual(['/boite/8'])
  document.removeEventListener('click', watch)
})
