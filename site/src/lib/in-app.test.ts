import { expect, test } from 'vitest'
import { inApp } from './in-app'

const to = (path: string, place = '') => inApp(new URL(path, location.origin), place)

test('un écran de l’application se change sur place, une page du serveur se charge', () => {
  for (const one of ['/a-faire', '/equipe', '/taches?voir=finies', '/groupe/boutique', '/reglages', '/compte']) expect(to(one)).toBe(one)
  for (const one of ['/personnes', '/projets', '/edit/_/brief', '/entrer?vers=/a-faire', '/sortir', 'https://claude.ai/code/x']) expect(to(one)).toBeNull()
  expect(to('/projet/boutique')).toBe('/groupe/boutique')
})

test('dans une organisation, une adresse sans son préfixe recharge la page', () => {
  expect(to('/o/atelier/taches', '/o/atelier')).toBe('/taches')
  expect(to('/compte', '/o/atelier')).toBeNull()
  expect(to('/o/autre/a-faire', '/o/atelier')).toBeNull()
})
