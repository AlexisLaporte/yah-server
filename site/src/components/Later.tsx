import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { laterDays } from '@/lib/later'
import { nextDay } from '@/lib/todos'

type Given = { today: string; due: string | null; isBusy: boolean; onPick: (until: string) => void; variant?: 'outline' | 'ghost'; className?: string }

/** « Plus tard » ouvre les jours, et un appui range ; « Autre jour » laisse choisir la date. À poser dans une rangée qui passe à la ligne. */
export function Later({ today, due, isBusy, onPick, variant = 'outline', className }: Given) {
  const [isOpen, setIsOpen] = useState(false), [on, setOn] = useState<string | null>(null)
  return (
    <>
      <Button variant={variant} className={className} disabled={isBusy} aria-expanded={isOpen} onClick={() => { setIsOpen(!isOpen); setOn(null) }}>Plus tard</Button>
      {isOpen && (
        <div role="group" aria-label="Jusqu'à quand" className="order-last flex w-full flex-wrap items-center gap-2">
          {laterDays(today, due).map(day => <Button key={day.until} disabled={isBusy} onClick={() => onPick(day.until)}>{day.said}</Button>)}
          <Button variant="ghost" disabled={isBusy} aria-expanded={on !== null} onClick={() => setOn(on === null ? nextDay(today) : null)}>Autre jour</Button>
          {on !== null && (
            <form className="flex w-full flex-wrap items-center gap-2" onSubmit={event => { event.preventDefault(); onPick(on) }}>
              <input type="date" required min={nextDay(today)} value={on} onChange={event => setOn(event.target.value)} aria-label="Le jour où elle revient" className="min-h-11 rounded-full border border-line bg-desk px-3.5 text-base lg:text-sm" />
              <Button type="submit" disabled={isBusy || !on}>Ranger jusque-là</Button>
            </form>
          )}
        </div>
      )}
    </>
  )
}
