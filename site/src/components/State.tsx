import type { State } from '@/api/queries'
import { cn } from '@/lib/cn'
import { STATE_NAMES } from '@/lib/roles'

const DOTS: Record<State, string> = {
  waiting: 'bg-wait-dot', working: 'bg-run', idle: 'bg-idle-dot', closed: 'border-[1.5px] border-idle-dot bg-desk',
}
const TEXTS: Record<State, string> = { waiting: 'text-wait', working: 'text-run', idle: 'text-mute', closed: 'text-mute' }

export const Dot = ({ state, className }: { state: State; className?: string }) => (
  <span aria-hidden className={cn('inline-block size-2 shrink-0 rounded-full', DOTS[state], className)} />
)

/** L'état porté par la pastille d'un rôle, sans texte à l'écran ; son nom reste donné au survol et aux lecteurs d'écran. */
const FILLS: Record<State, string> = {
  waiting: 'bg-wait-dot text-[#252423]', working: 'bg-run text-desk', idle: 'bg-hair text-ink', closed: 'border-[1.5px] border-line text-mute',
}
export const Badge = ({ state, children }: { state: State; children: string }) => (
  <span title={STATE_NAMES[state]} className={cn('flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-bold', FILLS[state])}>
    <span aria-hidden>{children}</span><span className="sr-only">{STATE_NAMES[state]}</span>
  </span>
)

export const stateText = (state: State) => cn('font-semibold', TEXTS[state])
