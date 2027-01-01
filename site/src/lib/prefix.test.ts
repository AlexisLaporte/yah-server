import { expect, test } from 'vitest'
import { placed } from './place'

const SOURCES = import.meta.glob(['../**/*.tsx', '!../**/*.test.tsx'], { query: '?raw', import: 'default', eager: true }) as Record<string, string>

// Une seconde organisation ne s'ouvre que si aucun lien n'oublie son préfixe (docs/api.md) : <Link>, ou at().
test("aucun lien ni formulaire n'écrit une adresse nue", () => {
  const bare = Object.entries(SOURCES).flatMap(([name, text]) => [...text.matchAll(/<(?:a\b[^>]*?\bhref|form\b[^>]*?\baction)=(?:"\/|\{`\/)[^\n]{0,60}/g)].map(found => `${name} : ${found[0]}`))
  expect(Object.keys(SOURCES).length).toBeGreaterThan(20)
  expect(bare).toEqual([])
})

test("les pages du service n'ont pas de préfixe, les autres oui", () => {
  for (const one of ['/compte', '/personnes', '/groupes', '/groupes/chez?c=2&g=mare', '/projets', '/projets?p=3', '/projets/creer', '/entrer?vers=/compte']) expect(placed(one, '/o/atelier')).toBe(one)
  for (const one of ['/a-faire', '/taches', '/groupe', '/equipe/x', '/edit', '/reglages', '/boite/3', '/projets/nouveau']) expect(placed(one, '/o/atelier')).toBe(`/o/atelier${one}`)
})
