import type { ReactNode } from 'react'

/** Le texte tel quel ; seules les adresses de yah même s'ouvrent, jamais celle d'ailleurs qu'un agent aurait écrite (de même dans yah/ui_boite.py). */
export function withOwnLinks(text: string, origin = location.origin): ReactNode[] {
  const own = new RegExp(`(${origin.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}/(?:[\\w\\-./?=%&]*[\\w\\-/=%])?)`, 'u')
  return text.split(own).map((part, at) => at % 2 ? <a key={at} href={part} className="underline underline-offset-2">{part}</a> : part)
}
