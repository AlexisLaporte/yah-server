import { useState } from 'react'
import { stateText } from '@/components/State'
import { cn } from '@/lib/cn'
import { type Crew, crewSaid } from '@/lib/crews'

const KEY = 'yah.equipes-pliees'

/** Ce qu'elle a plié ou déplié, équipe par équipe, retenu sur l'appareil. */
export function useCrews() {
  const [choices, setChoices] = useState<Record<string, boolean>>(() => JSON.parse(localStorage.getItem(KEY) ?? '{}'))
  const toggle = ({ chief, isFolded }: Crew) => {
    const next = { ...choices, [chief]: !isFolded }
    localStorage.setItem(KEY, JSON.stringify(next))
    setChoices(next)
  }
  return { choices, toggle }
}

/** Une grande équipe en une ligne, qu'un appui plie ou déplie. */
export function CrewLine({ crew, onToggle, inset = 0, className }: { crew: Crew; onToggle: (crew: Crew) => void; inset?: number; className?: string }) {
  const [chief, size, ...counts] = crewSaid(crew)
  return (
    <li>
      <button type="button" aria-expanded={!crew.isFolded} onClick={() => onToggle(crew)} style={{ paddingLeft: `${inset + crew.depth * 0.9}rem` }}
        className={cn('flex min-h-12 w-full items-center border-b border-hair text-left hover:bg-card', className)}>
        <span className="py-2 text-sm">
          <span aria-hidden className="mr-2 inline-block w-3">{crew.isFolded ? '▸' : '▾'}</span>
          <b className="wrap-anywhere">{chief}</b> <span className="text-mute">· {size}</span>
          {counts.map((count, at) => <span key={count} className={cn('font-semibold', stateText(crew.working && !at ? 'working' : 'waiting'))}> · {count}</span>)}
        </span>
      </button>
    </li>
  )
}
