import type { MouseEvent } from 'react'

/** Un appui n'importe où sur une carte ouvre sa demande, par le lien de son titre ; ses boutons et ses champs gardent le leur, comme un texte qu'on sélectionne. */
export function openCard(event: MouseEvent<HTMLElement>) {
  if ((event.target as Element).closest('a, button, input, textarea, select, label, form') || window.getSelection()?.toString()) return
  event.currentTarget.querySelector<HTMLAnchorElement>('h3 a')?.click()
}
