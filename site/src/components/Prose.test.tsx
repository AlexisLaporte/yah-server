import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { Prose } from './Prose'

afterEach(cleanup)

test('le gras, les listes et le code sont mis en forme', () => {
  const { container } = render(<Prose text={'**Fait** : deux points\n- **un** : `git log`\n- deux\n\n| a | b |\n|---|---|\n| 1 | 2 |'} />)
  expect(screen.getByText('Fait').tagName).toBe('STRONG')
  expect(container.querySelectorAll('li')).toHaveLength(2)
  expect(screen.getByText('git log').tagName).toBe('CODE')
  expect(container.querySelector('td')?.textContent).toBe('1')
  expect(container.textContent).not.toContain('**')
})

test("un lien dont les mots cachent l'adresse la montre à côté", () => {
  const { container } = render(<Prose text={'[https://exemple.org](https://ailleurs.example/x) et https://exemple.org/y'} />)
  expect(container.textContent).toBe('https://exemple.org (ailleurs.example) et https://exemple.org/y')
})

test("rien de ce qu'écrit une session n'est interprété ni chargé", () => {
  const { container } = render(<Prose text={'<img src="https://ailleurs.example/x"> <script>alert(1)</script>\n\n![plan](https://ailleurs.example/y)\n\n[ici](javascript:alert(1)) et [là](https://exemple.org)'} />)
  expect(container.querySelector('img, script')).toBeNull()
  expect(container.textContent).toContain('plan')
  expect([...container.querySelectorAll('a')].map(one => one.getAttribute('href'))).toEqual(['https://exemple.org'])
})
