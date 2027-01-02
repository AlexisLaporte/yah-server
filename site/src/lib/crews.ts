import type { Role } from '@/api/queries'
import { type Line, type Section, shownState } from '@/lib/roles'

/** Au-delà, une équipe se tient en une ligne, qu'un appui déplie. */
export const LARGE = 6

/** Une demande ou une question de ce rôle est chez la personne. */
const needsHer = (role: Role): boolean => role.asks > 0 || shownState(role) === 'waiting'

/** La ligne d'une grande équipe : son chef, ses rôles (ceux dont il est le manager), ceux au travail et ceux qui l'attendent, chef compris. */
export type Crew = { chief: string; depth: number; size: number; working: number; waiting: number; isFolded: boolean }
export type Row = { crew: Crew } | { line: Line }

/** « oto jardin · 14 rôles · 3 au travail · 1 t'attend » ; un compte à zéro ne s'écrit pas. */
export const crewSaid = ({ chief, size, working, waiting }: Crew): string[] => [
  chief, `${size} rôles`, working ? `${working} au travail` : '', waiting ? `${waiting} ${waiting > 1 ? "t'attendent" : "t'attend"}` : '',
].filter(Boolean)

/** L'organigramme d'une section, ses grandes équipes pliées. Pliée, une équipe garde sous sa ligne ceux qui l'attendent, et celui qu'on lit (`current`).
 * `everyone` : tous les rôles, pour compter une équipe dont des rôles sont d'un autre groupe ; `choices` : ce qu'elle a plié ou déplié. */
export function foldedOf({ roles, lines, closed }: Section, everyone: Role[], choices: Record<string, boolean>, current?: string): { rows: Row[]; closed: Role[] } {
  const rows: Row[] = [], hidden = new Set<string>()
  const under = (chief: Role): Role[] => roles.filter(one => one.manager === chief.name).flatMap(one => [one, ...under(one)])
  for (const line of lines) {
    const { role, depth } = line
    if (hidden.has(role.name)) continue
    const members = everyone.filter(one => one.manager === role.name)
    if (members.length <= LARGE) { rows.push({ line }); continue }
    const isFolded = choices[role.name] ?? true
    rows.push({ crew: {
      chief: role.name, depth, size: members.length, isFolded,
      working: members.filter(one => shownState(one) === 'working').length, waiting: [role, ...members].filter(needsHer).length,
    } })
    if (!isFolded) { rows.push({ line }); continue }
    for (const one of [role, ...under(role)]) {
      hidden.add(one.name)
      if (needsHer(one) || one.name === current) rows.push({ line: { role: one, depth: depth + 1, boss: null } })
    }
  }
  return { rows, closed: closed.filter(one => !hidden.has(one.name)) }
}
