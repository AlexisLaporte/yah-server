import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Composer } from './Composer'

afterEach(() => { cleanup(); sessionStorage.clear() })
const show = (onSend: (text: string) => Promise<unknown>) => render(<Composer place="a" label="Écrire" hint="" isBusy={false} error={null} onSend={onSend} />)
const field = () => screen.getByLabelText('Écrire') as HTMLTextAreaElement

test('envoyé, le champ se vide ; refusé, le texte reste et survit à un rechargement', async () => {
  const onSend = vi.fn().mockRejectedValueOnce(new Error('non')).mockResolvedValue({})
  show(onSend)
  fireEvent.change(field(), { target: { value: 'Bonjour' } })
  fireEvent.click(screen.getByLabelText('Envoyer'))
  await waitFor(() => expect(onSend).toHaveBeenCalledWith('Bonjour'))
  cleanup()
  show(onSend)
  expect(field().value).toBe('Bonjour')
  fireEvent.click(screen.getByLabelText('Envoyer'))
  await waitFor(() => expect(field().value).toBe(''))
  // Le champ se vide à l'écran juste avant que ce qui en était gardé s'efface.
  await waitFor(() => expect(sessionStorage.length).toBe(0))
})
