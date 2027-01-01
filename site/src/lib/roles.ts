import type { Project, Role, State, Team } from '@/api/queries'

/** Les noms du lexique (docs/lexique.md). */
export const STATE_NAMES: Record<State, string> = {
  waiting: 'attend ta réponse', working: 'au travail', idle: 'au repos', closed: 'fermé',
}

/** L'état à montrer : arrêté au démarrage par une question, il n'est pas fermé, il attend la personne. */
export const shownState = (role: Role): State => (role.startup ? 'waiting' : role.state)

export type Filter = 'all' | State

const plain = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

/** Un rôle à sa place : `depth`, combien de managers il a dans son projet ; dans une liste à plat, `boss` nomme le sien. */
export type Line = { role: Role; depth: number; boss: string | null }
/** `closed` : les rôles fermés dont personne n'est ouvert sous eux, dits en une ligne. */
export type Section = { name: string; title: string; href: string | null; color?: string | null; roles: Role[]; lines: Line[]; closed: Role[] }

/** L'organigramme d'un projet : chacun sous son manager, dans l'ordre de yah. */
export function treeOf(roles: Role[]): Pick<Section, 'lines' | 'closed'> {
  const names = new Set(roles.map(one => one.name)), closed: Role[] = []
  const walk = (role: Role, depth: number): Line[] => {
    const at = closed.length
    const crew = roles.filter(one => one.manager === role.name).flatMap(one => walk(one, depth + 1))
    if (crew.length || shownState(role) !== 'closed') return [{ role, depth, boss: null }, ...crew]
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
    ...(strays.length ? [{ name: '', title: 'Hors groupe', roles: strays, href: null }] : [])]
  if (!words.length && filter === 'all') return all.map(one => ({ ...one, ...treeOf(one.roles) }))
  const isShown = (role: Role, project: string) => words.length
    ? words.every(word => plain(`${role.name} ${project}`).includes(word))
    : shownState(role) === filter
  return all.map(one => ({
    ...one, closed: [], lines: one.roles.filter(role => isShown(role, one.title)).map(role => ({ role, depth: 0, boss: role.manager })),
  })).filter(one => one.lines.length)
}

export const everyRole = (team: Team): Role[] => [...team.projects.flatMap(one => one.roles), ...team.strays]

/** Combien de tâches un rôle porte. */
export const countsSaid = ({ counts }: Role): string =>
  [counts.news > counts.infos && `${counts.news - counts.infos} à lire`, counts.infos && `${counts.infos} info${counts.infos > 1 ? 's' : ''}`, counts.now && `${counts.now} maintenant`, counts.later && `${counts.later} plus tard`].filter(Boolean).join(' · ')

/** Qui sa tâche en cours attend : un constat, la personne n'a rien à y faire. */
export function waitsSaid(role: Role): string {
  if (!role.current || role.state === 'working' || role.state === 'waiting') return ''
  const names = role.waitsOn, more = names.length - 2
  return names.length ? `attend ${names.slice(0, 2).join(', ')}${more > 0 ? ` et ${more} autre${more > 1 ? 's' : ''}` : ''}` : ''
}

/** Ce que deviendra un message envoyé à ce rôle. */
export function deliverySaid(role: Role): string {
  if (role.startup) return `Arrêté au démarrage : ton message sera lu après ta réponse sur ${role.startup.machine}.`
  if (role.state === 'closed') return role.machine ? `Ton message rouvre sa session sur ${role.machine}.` : 'Ton message ouvre sa session.'
  if (role.state === 'working') return 'Au travail : ton message sera lu à la fin du tour en cours.'
  if (role.sessions.some(one => one.state === 'waiting')) return "Une question l'arrête à son écran : ton message sera lu après la réponse."
  return 'Session libre : ton message la relance.'
}

type Opening = NonNullable<Role['opening']>
const REFUSED: Record<NonNullable<Opening['why']>, string> = {
  held: 'un programme tient déjà sa conversation.',
  left: 'une session a quitté ce rôle. Reprends-le depuis un terminal.',
  sessions: 'trop de sessions sont déjà ouvertes sur sa machine.',
  memory: "sa machine n'a plus assez de mémoire.",
  account: 'le compte Claude de sa machine ne répond pas.',
  folder: 'son dossier de travail est introuvable sur sa machine.',
  conversation: 'sa conversation est introuvable sur sa machine.',
  failed: 'sa machine a rencontré une erreur. Le détail est dans son journal.',
}
function openingSaid({ state, why }: Opening): string {
  if (state === 'asked') return 'Ouverture demandée : sa machine va la voir.'
  if (state === 'starting') return "Sa session s'ouvre…"
  if (state === 'silent') return "Sa machine a pris la demande, mais rien ne s'est ouvert en 5 minutes."
  if (state === 'expired') return "Pas ouvert : sa machine n'a pas pris la demande en 10 minutes."
  return `Pas ouvert : ${REFUSED[why ?? 'failed']}`
}

/** Fermé, où en est son ouverture ; vide s'il est ouvert, ou s'il suffit de le demander. */
export function doorSaid({ startup, opening, cannotOpen }: Role): string {
  if (startup) return startup.reason === 'trust' && startup.folder
    ? `Sa session attend ta réponse sur ${startup.machine}\u00a0: faire confiance au dossier ${startup.folder}\u00a0?`
    : `Sa session attend ta réponse à son écran, sur ${startup.machine}.`
  return [opening && openingSaid(opening), cannotOpen && `Ne s'ouvre pas d'ici : ${cannotOpen}.`].filter(Boolean).join(' ')
}

export const roleLink = (name: string) => `/equipe/${encodeURIComponent(name)}`
export const talkLink = (name: string) => `/conversation/${encodeURIComponent(name)}`
export const shortNumber = (id: number) => `n° ${String(id).slice(-3)}`
export const initials = (name: string) => name.split(' ').slice(0, 2).map(word => word[0]).join('').toUpperCase()
