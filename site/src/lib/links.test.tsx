import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { withOwnLinks } from './links'

afterEach(cleanup)

test("seules les adresses de yah s'ouvrent, sans la ponctuation qui les suit", () => {
  const text = 'Retire son accès : https://yah.test/projet/mon%20jardin?voir=equipe. Vois https://yah.test.ailleurs.example/x, https://ailleurs.example/https:/y et <b>rien</b>'
  const { container } = render(<p>{withOwnLinks(text, 'https://yah.test')}</p>)
  expect(container.textContent).toBe(text)
  expect(screen.getAllByRole('link').map(one => one.getAttribute('href'))).toEqual(['https://yah.test/projet/mon%20jardin?voir=equipe'])
})
