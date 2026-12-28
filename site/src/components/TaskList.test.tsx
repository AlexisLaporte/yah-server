import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import type { Listed } from '@/api/queries'
import { TaskList } from './TaskList'

afterEach(cleanup)

const task: Listed = { id: 1412, subject: 'Essai du portail', urgency: 'low', starred: false, priority: null, due: null, steps: [], whole: null }

test("les étapes d'une demande : leur avancement, qui fait quoi, et celle qui t'attend", () => {
  render(<TaskList title="Maintenant" tasks={[{ ...task, steps: [
    { id: 1, subject: 'Préparer', role: 'atelier ui', tone: 'done', said: 'faite' },
    { id: 2, subject: 'Choisir', role: 'atelier coo', tone: 'waiting', said: 'attend ta réponse' }] }]} />)
  expect(screen.getByText(/1 étape sur 2 finie/)).toBeTruthy()
  expect(screen.getByText(/une étape t'attend/)).toBeTruthy()
  expect(screen.getByText('Choisir').closest('a')!.getAttribute('href')).toBe('/demande/2')
})

test("une étape dit l'ensemble dont elle vient, et une demande simple reste comme avant", () => {
  render(<TaskList title="Maintenant" tasks={[{ ...task, whole: { id: 9, subject: 'Tout', role: 'atelier coo' } }, { ...task, id: 3, subject: 'Seule' }]} />)
  expect(screen.getByText('étape de : Tout (atelier coo)')).toBeTruthy()
  expect(screen.queryByText(/finie/)).toBeNull()
})
