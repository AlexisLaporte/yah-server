import { type KeyboardEvent, useEffect, useId, useState } from 'react'
import { PLACE } from '@/lib/place'
import { Button } from './ui/button'
import { Up } from './ui/icons'

/** Le champ pour écrire. Ce qui est tapé survit à un rechargement, jusqu'à l'envoi (`place` : où c'est gardé). */
export function Composer({ place, label, hint, isBusy, error, onSend }: {
  place: string; label: string; hint: string; isBusy: boolean; error: Error | null; onSend: (text: string) => Promise<unknown>
}) {
  // Avec l'organisation : un texte commencé dans l'une ne réapparaît pas dans l'autre.
  const key = `yah:${PLACE && `${PLACE}:`}${place}`, hintId = useId()
  const [text, setText] = useState(() => sessionStorage.getItem(key) ?? '')
  useEffect(() => {
    if (text) sessionStorage.setItem(key, text)
    else sessionStorage.removeItem(key)
  }, [key, text])
  const send = () => {
    if (!text.trim() || isBusy) return
    // Refusé, le texte reste ; ce qui a été tapé pendant l'envoi aussi.
    onSend(text).then(() => setText(now => (now === text ? '' : now)), () => undefined)
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault()
      send()
    }
  }
  return (
    <form className="flex flex-col gap-1.5 px-4 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))] lg:px-6"
      onSubmit={event => { event.preventDefault(); send() }}>
      <div className="flex items-end gap-2">
        <textarea rows={1} value={text} onChange={event => setText(event.target.value)} onKeyDown={onKeyDown} aria-label={label} aria-describedby={hintId} placeholder={label}
          className="field-sizing-content max-h-40 min-h-[46px] flex-1 resize-none rounded-[23px] border border-edge bg-desk px-4 py-3 text-base leading-snug" />
        <Button type="submit" variant="primary" size="icon" aria-label="Envoyer" disabled={isBusy || !text.trim()}><Up /></Button>
      </div>
      <p id={hintId} role={error ? 'alert' : undefined} className={error ? 'text-xs text-fail' : 'text-xs text-mute'}>{error ? `Pas envoyé : ${error.message}` : hint}</p>
    </form>
  )
}
