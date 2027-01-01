import { expect, test } from 'vitest'
import { between, linksOf, ME, radiusOf, strongest } from './flow'

const links = linksOf({ days: 7, loads: [], exchanges: [{ sender: 'a', to: 'b', messages: 5 }, { sender: 'b', to: 'a', messages: 4 }, { sender: 'a', to: null, messages: 8 }, { sender: 'c', to: 'c', messages: 99 }] })

test('les paires les plus fortes comptent les deux sens, et un agent ne s’écrit pas à lui-même', () => {
  expect(links).toHaveLength(3)
  expect(strongest(links, 1).map(one => one.messages)).toEqual([5, 4])
})

test('entre groupes, les messages s’additionnent ; dans un groupe, rien', () => {
  const groups: Record<string, string> = { a: 'x', b: 'x', [ME]: ME }
  expect(between(links, name => groups[name] ?? null)).toEqual([{ from: 'x', to: ME, messages: 8 }])
})

test('la taille reste bornée', () => {
  expect(radiusOf(0, 100)).toBe(6)
  expect(radiusOf(900, 100)).toBe(18)
})
