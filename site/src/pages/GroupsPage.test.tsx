import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Group } from '@/api/groups'
import type { Members } from '@/api/members'
import { GroupsPage } from './GroupsPage'

const card = (text: string, version: number) => ({ text, version, author: 'personne', at: 0 }) as unknown as Group['brief']
let group: Group, members: Members, sent: { path: string; body: unknown }[], refusal: { status: number; detail: string; reason?: string } | null

beforeEach(() => {
  group = { name: 'boutique', isActive: true, version: 2, color: null, colors: ['rose'], folder: null, brief: card('Ouvrir en janvier.', 4), current: null, people: [],
    archive: { stamp: 's1', roles: ['boutique dev'], tasks: 2 }, archiveBlocked: null, archivedRoles: [], can: ['write', 'color', 'folder', 'task', 'archive'] } as Group
  members = { members: [{ account: 7, name: 'Lou', link: 1, groups: [], tasks: [] }, { account: 8, name: 'Sam', link: 2, groups: [{ group: 'boutique', place: 'intervenant', since: '2026-03-01' }], tasks: [{ id: 1301, title: 'Relire le devis', since: '2026-03-02' }] }],
    groups: ['boutique'], places: ['intervenant', 'observateur'], roles: { active: 1, private: 0 }, invited: [] }
  sent = []; refusal = null
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const say = (body: unknown, status = 200, headers = {}) => new Response(JSON.stringify(body), { status, headers })
    if (init.method === 'POST') {
      sent.push({ path, body: JSON.parse(String(init.body)) })
      if (refusal) return say({ detail: refusal.detail }, refusal.status, refusal.reason ? { 'Yah-Reason': refusal.reason } : {})
      if (path === '/api/membres/retirer') members = { ...members, members: members.members.map(one => ({ ...one, groups: [] })) }
      return say(path.startsWith('/api/membres') ? members : group)
    }
    if (path.startsWith('/api/groups/')) return say(group)
    if (path === '/api/membres') return say(members)
    if (path === '/api/groupes') return say({ isOpen: true, linked: [], entered: [] })
    if (path.startsWith('/api/tasks')) return say({ tasks: [], next: null })
    return say({ person: 'Camille', waiting: 0, hasAccount: true, archivedProjects: 0, strays: [], projects: [{ name: 'boutique', title: 'boutique', about: '', color: null, roles: [], stopped: 0, tasks: 0 }] })
  })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const show = (tab: string) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[`/groupe/boutique?voir=${tab}`]}><Routes><Route path="/groupe/:group?" element={<GroupsPage />} /></Routes></MemoryRouter>
  </QueryClientProvider>,
)
const button = (name: string | RegExp) => screen.findByRole<HTMLButtonElement>('button', { name })

test("personne n'est coché d'avance, et ce qui s'ouvre se dit avant le bouton", async () => {
  show('membres')
  fireEvent.click(await button("Faire entrer quelqu'un"))
  const lou = screen.getByRole<HTMLInputElement>('checkbox', { name: 'Lou' })
  expect(lou.checked).toBe(false)
  expect((await button('Faire entrer')).disabled).toBe(true)
  fireEvent.click(lou)
  fireEvent.change(screen.getByRole('combobox', { name: /À quelle place/ }), { target: { value: 'observateur' } })
  expect(screen.getByText(/même écrits avant aujourd'hui/)).toBeTruthy()
  fireEvent.click(await button('Faire entrer Lou'))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/membres/place', body: { accounts: [7], group: 'boutique', place: 'observateur' } }]))
})

test("une connexion trop ancienne mène à la refaire, puis revient ici", async () => {
  refusal = { status: 403, detail: "reconnecte-toi avant d'ouvrir quelque chose à quelqu'un", reason: 'connexion-recente' }
  show('membres')
  fireEvent.click(await button('Changer la place de Sam'))
  fireEvent.click(await button('Faire de Sam un observateur'))
  expect((await screen.findByRole('link', { name: 'Me reconnecter' })).getAttribute('href')).toBe(`/entrer?vers=${encodeURIComponent('/groupe/boutique?voir=membres')}`)
})

test('retirer quelqu\'un dit ce qui lui reste ouvert, et propose de le fermer, avant et après', async () => {
  show('membres')
  fireEvent.click(await button('Retirer Sam'))
  expect(screen.getByText('Relire le devis')).toBeTruthy()
  expect(screen.getByText(/il faudra l'inviter de nouveau/)).toBeTruthy()
  fireEvent.click(await button('Retirer Sam du groupe'))
  await screen.findByText(/n'est plus dans ce groupe/)
  fireEvent.click(await button('Fermer'))
  await waitFor(() => expect(sent.at(-1)).toEqual({ path: '/api/membres/fermer', body: { account: 8, id: 1301 } }))
})

test("un texte changé entre-temps ne s'écrase pas sans être lu, et le brouillon reste", async () => {
  show('but')
  fireEvent.click(await button('Modifier « But et règles »'))
  const field = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'But et règles' })
  fireEvent.change(field, { target: { value: 'Ouvrir en février.' } })
  refusal = { status: 412, detail: 'ce texte a changé' }
  group = { ...group, brief: card('Ouvrir en mars.', 5) }
  fireEvent.click(await button('Enregistrer'))
  await screen.findByText('Ouvrir en mars.')
  expect(field.value).toBe('Ouvrir en février.')
  expect((await button('Enregistrer')).disabled).toBe(true)
  refusal = null
  fireEvent.click(await button("J'ai lu, garder le mien"))
  fireEvent.click(await button('Enregistrer'))
  await waitFor(() => expect(sent.at(-1)).toEqual({ path: '/api/groups/boutique/text/brief', body: { text: 'Ouvrir en février.', version: 5 } }))
})

test("archiver dit d'abord ce qui sera abandonné, et rend l'état montré", async () => {
  show('reglages')
  fireEvent.click(await button('Archiver…'))
  expect(screen.getByText(/2 tâches en cours seront abandonnées/)).toBeTruthy()
  fireEvent.click(await button('Archiver « boutique »'))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/groups/boutique/archive', body: { stamp: 's1' } }]))
})

test('une tâche pour toi, avec un agent ou sans, dit à qui elle va', async () => {
  show('')
  fireEvent.change(await screen.findByRole('textbox', { name: 'Nouvelle tâche' }), { target: { value: 'Relire le devis' } })
  const who = screen.getByRole('combobox', { name: 'Pour qui' })
  expect(within(who).getAllByRole('option').map(one => one.textContent)).toEqual(['Pour qui ?', 'Toi'])
  fireEvent.change(who, { target: { value: 'h:personne' } })
  fireEvent.click(await button('Ajouter'))
  await waitFor(() => expect(sent).toEqual([{ path: '/api/tasks', body: { subject: 'Relire le devis', group: 'boutique', human: 'personne' } }]))
})
