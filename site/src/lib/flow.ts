import type { components } from '@/api/schema'

/** La réponse de GET /api/flow ; `sender` et `to` à null : la personne. */
export type Flow = components['schemas']['Flow']

/** La personne, parmi les noms d'agents : aucun ne peut être vide. */
export const ME = ''
export type Link = { from: string; to: string; messages: number }

export const linksOf = (flow: Flow): Link[] => flow.exchanges.map(one => ({ from: one.sender ?? ME, to: one.to ?? ME, messages: one.messages })).filter(one => one.from !== one.to)

/** Les liens des paires les plus fortes, les deux sens ensemble : au-delà, le dessin n'est qu'une pelote. */
export function strongest(links: Link[], pairs = 60): Link[] {
  const keyOf = (one: Link) => [one.from, one.to].sort().join('\n'), totals = new Map<string, number>()
  for (const one of links) totals.set(keyOf(one), (totals.get(keyOf(one)) ?? 0) + one.messages)
  const kept = new Set([...totals].sort((a, b) => b[1] - a[1]).slice(0, pairs).map(([key]) => key))
  return links.filter(one => kept.has(keyOf(one)))
}

/** Les liens d'un groupe à un autre, additionnés, un par sens. `groupOf` rend null pour un nom que le dessin n'a pas. */
export function between(links: Link[], groupOf: (name: string) => string | null): Link[] {
  const sums = new Map<string, Link>()
  for (const one of links) {
    const from = groupOf(one.from), to = groupOf(one.to)
    if (from === null || to === null || from === to) continue
    const key = `${from}\n${to}`, held = sums.get(key)
    sums.set(key, { from, to, messages: (held?.messages ?? 0) + one.messages })
  }
  return [...sums.values()]
}

/** La taille d'un agent : sa surface suit ses tâches finies, bornée. */
export const radiusOf = (done: number, most: number): number => (most ? 6 + 12 * Math.sqrt(Math.min(done, most) / most) : 8)
