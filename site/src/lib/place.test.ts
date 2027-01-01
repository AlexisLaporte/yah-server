import { expect, test } from 'vitest'
import { placed, placeOf } from './place'

test("l'organisation se lit dans l'adresse, et rien d'autre", () => {
  expect(placeOf('/o/atelier/taches/12')).toBe('/o/atelier')
  expect(placeOf('/o/atelier')).toBe('/o/atelier')
  expect(placeOf('/taches')).toBe('')
  expect(placeOf('/ou/atelier')).toBe('')
})

test("les adresses d'un espace prennent le préfixe, celles du service jamais", () => {
  expect(placed('/api/tasks?which=mine', '/o/atelier')).toBe('/o/atelier/api/tasks?which=mine')
  expect(placed('/api/groupes', '/o/atelier')).toBe('/api/groupes')
  expect(placed('/api/membres', '/o/atelier')).toBe('/api/membres')
  expect(placed('/api/tasks', '')).toBe('/api/tasks')
})
