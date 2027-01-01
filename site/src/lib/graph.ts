import type { Role, Team } from '@/api/queries'

/** Le graphe des agents : des places tirées de la seule structure (groupes, chefs), jamais des états, pour qu'elles ne bougent pas. */
export type Group = { key: string; title: string; color: string; roles: Role[] }
export type Point = { x: number; y: number }
export type Bubble = { group: Group; x: number; y: number; r: number }

const PALETTE = ['turquoise', 'violet', 'orange', 'bleu', 'rose', 'vert', 'olive', 'sable', 'rouge']
const byName = (a: Role, b: Role) => a.name.localeCompare(b.name, 'fr')

export function groupsOf(team: Team): Group[] {
  const all = [...team.projects.map(one => ({ key: one.name, title: one.title, color: one.color, roles: one.roles })),
    ...(team.strays.length ? [{ key: '', title: 'Hors groupe', color: null, roles: team.strays }] : [])]
  return all.filter(one => one.roles.length).map((one, index) => ({ ...one, color: `var(--g-${one.color ?? PALETTE[index % PALETTE.length]})` }))
}

type Node = { role: Role; kids: Node[]; leaves: number; depth: number }

/** Les arbres d'un groupe ; un chef hors du groupe, ou une boucle, fait une racine. */
export function forestOf(roles: Role[]): Node[] {
  const sorted = [...roles].sort(byName), names = new Set(sorted.map(one => one.name)), seen = new Set<string>()
  const walk = (role: Role, depth: number): Node => {
    seen.add(role.name)
    const kids = sorted.filter(one => one.manager === role.name && !seen.has(one.name)).map(one => walk(one, depth + 1))
    return { role, kids, depth, leaves: kids.reduce((sum, one) => sum + one.leaves, 0) || 1 }
  }
  const roots = sorted.filter(one => !one.manager || !names.has(one.manager)).map(one => walk(one, 0))
  return [...roots, ...sorted.filter(one => !seen.has(one.name)).map(one => walk(one, 0))]
}

export type SizeOf = (name: string) => number
/** Un groupe replié : ses agents en rond autour de leur chef, chacun avec la place que sa taille demande. */
function around(roles: Role[], sizeOf: SizeOf): { places: Map<string, Point>; r: number } {
  const roots = forestOf(roles), places = new Map<string, Point>(), shift = roots.length > 1 ? 1 : 0
  const flat = (nodes: Node[]): Node[] => nodes.flatMap(one => [one, ...flat(one.kids)])
  const all = flat(roots), deep = Math.max(...all.map(one => one.depth)) + shift, biggest = Math.max(...all.map(one => sizeOf(one.role.name)))
  const widths = new Map<Node, number>()
  const widthOf = (node: Node): number => {
    const wide = Math.max(sizeOf(node.role.name) * 2 + 9, node.kids.reduce((sum, one) => sum + widthOf(one), 0))
    widths.set(node, wide)
    return wide
  }
  const total = roots.reduce((sum, one) => sum + widthOf(one), 0)
  const radius: number[] = [0]
  for (let level = 1; level <= deep; level++) radius[level] = Math.max(radius[level - 1]! + biggest * 2 + 14, total / (2 * Math.PI))
  const set = (node: Node, from: number, to: number) => {
    const angle = (from + to) / 2, far = radius[node.depth + shift]!
    places.set(node.role.name, { x: far * Math.cos(angle), y: far * Math.sin(angle) })
    const crew = node.kids.reduce((sum, one) => sum + widths.get(one)!, 0)
    let at = from
    for (const kid of node.kids) { const span = (to - from) * widths.get(kid)! / crew; set(kid, at, at + span); at += span }
  }
  let at = -Math.PI / 2
  for (const root of roots) { const span = 2 * Math.PI * widths.get(root)! / total; set(root, at, at + span); at += span }
  return { places, r: radius[deep]! + biggest + 14 }
}

const ME = 40, GAP = 46
/** Tous les groupes repliés, serrés autour de la personne : le plus gros d'abord, à la première place libre d'une spirale. */
export function packed(groups: Group[], sizeOf: SizeOf = () => 8): { bubbles: Bubble[]; places: Map<string, Point> } {
  const bubbles: Bubble[] = [], places = new Map<string, Point>()
  for (const group of [...groups].sort((a, b) => b.roles.length - a.roles.length || a.title.localeCompare(b.title, 'fr'))) {
    const inner = around(group.roles, sizeOf)
    for (let turn = 0; ; turn += 0.12) {
      const far = ME + inner.r + turn * 5, x = far * 1.45 * Math.cos(turn - 2.6), y = far * Math.sin(turn - 2.6)
      if (Math.hypot(x, y) < ME + inner.r + GAP || bubbles.some(one => Math.hypot(x - one.x, y - one.y) < one.r + inner.r + GAP)) continue
      bubbles.push({ group, x, y, r: inner.r })
      inner.places.forEach((point, name) => places.set(name, { x: x + point.x, y: y + point.y }))
      break
    }
  }
  return { bubbles, places }
}

/** Un groupe déplié : un arbre qui se lit de gauche à droite, un agent par ligne au bout des branches. */
export function unfolded(group: Group): Map<string, Point> {
  const places = new Map<string, Point>()
  let line = 0
  const set = (node: Node): number => {
    const y = node.kids.length ? node.kids.map(set).reduce((sum, one, _, all) => sum + one / all.length, 0) : line++ * 46
    places.set(node.role.name, { x: node.depth * 250, y })
    return y
  }
  forestOf(group.roles).forEach(set)
  return places
}
