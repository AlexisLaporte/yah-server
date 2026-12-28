import type { Project, Role, State, Team } from '@/api/queries'

/** Les noms du lexique (docs/lexique.md). */
export const STATE_NAMES: Record<State, string> = {
  waiting: 'attend ta réponse', working: 'au travail', idle: 'au repos', closed: 'fermé',
}

/** Une demande dans la boîte de la personne compte autant qu'une question à l'écran. */
export const stateOf = (role: Role): State => role.asks > 0 ? 'waiting' : role.state

export type Filter = 'all' | State

const plain = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

/** Un rôle à sa place : `depth`, combien de managers il a dans son projet ; dans une liste à plat, `boss` nomme le sien. */
export type Line = { role: Role; depth: number; boss: string | null }
/** `closed` : les rôles fermés dont personne n'est ouvert sous eux, dits en une ligne. */
export type Section = { name: string; title: string; href: string | null; roles: Role[]; lines: Line[]; closed: Role[] }

/** L'organigramme d'un projet : chacun sous son manager, dans l'ordre de yah. */
export function treeOf(roles: Role[]): Pick<Section, 'lines' | 'closed'> {
  const names = new Set(roles.map(one => one.name)), closed: Role[] = []
  const walk = (role: Role, depth: number): Line[] => {
    const at = closed.length
    const crew = roles.filter(one => one.manager === role.name).flatMap(one => walk(one, depth + 1))
    if (crew.length || stateOf(role) !== 'closed') return [{ role, depth, boss: null }, ...crew]
    closed.splice(at, 0, role)
    return []
  }
  const lines = roles.filter(one => !one.manager || !names.has(one.manager)).flatMap(one => walk(one, 0))
  return { lines, closed }
}

/** Les projets et leurs rôles. Sans filtre, l'organigramme de chacun. Un filtre ou une recherche montre des listes à plat ; une
 * recherche regarde tous les rôles. */
export function sectionsOf(projects: Project[], strays: Role[], filter: Filter, query = ''): Section[] {
  const words = plain(query).split(/\s+/).filter(Boolean)
  const all = [...projects.map(one => ({ ...one, href: `/projet/${encodeURIComponent(one.name)}` as string | null })),
    ...(strays.length ? [{ name: '', title: 'Hors projet', roles: strays, href: null }] : [])]
  if (!words.length && filter === 'all') return all.map(one => ({ ...one, ...treeOf(one.roles) }))
  const isShown = (role: Role, project: string) => words.length
    ? words.every(word => plain(`${role.name} ${project}`).includes(word))
    : stateOf(role) === filter
  return all.map(one => ({
    ...one, closed: [], lines: one.roles.filter(role => isShown(role, one.title)).map(role => ({ role, depth: 0, boss: role.manager })),
  })).filter(one => one.lines.length)
}

export const everyRole = (team: Team): Role[] => [...team.projects.flatMap(one => one.roles), ...team.strays]

/** Combien de tâches un rôle porte. */
export const countsSaid = ({ counts }: Role): string =>
  [counts.news && `${counts.news} à lire`, counts.now && `${counts.now} maintenant`, counts.later && `${counts.later} plus tard`].filter(Boolean).join(' · ')

/** Qui sa tâche en cours attend : un constat, la personne n'a rien à y faire. */
export function waitsSaid(role: Role): string {
  if (!role.current || role.state === 'working' || role.state === 'waiting') return ''
  const names = role.waitsOn, more = names.length - 2
  return names.length ? `attend ${names.slice(0, 2).join(', ')}${more > 0 ? ` et ${more} autre${more > 1 ? 's' : ''}` : ''}` : ''
}

/** Ce que deviendra un message envoyé à ce rôle. */
export function deliverySaid(role: Role): string {
  if (role.state === 'closed') return role.machine ? `Ton message rouvre sa session sur ${role.machine}.` : 'Ton message ouvre sa session.'
  if (role.state === 'working') return 'Au travail : ton message sera lu à la fin du tour en cours.'
  if (role.sessions.some(one => one.state === 'waiting')) return "Une question l'arrête à son écran : ton message sera lu après la réponse."
  return 'Session libre : ton message la relance.'
}

export const roleLink = (name: string) => `/equipe/${encodeURIComponent(name)}`
export const talkLink = (name: string) => `/conversation/${encodeURIComponent(name)}`
export const shortNumber = (id: number) => `n° ${String(id).slice(-3)}`
export const initials = (name: string) => name.split(' ').slice(0, 2).map(word => word[0]).join('').toUpperCase()
