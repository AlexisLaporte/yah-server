import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

/** Une liste et ce qu'on en ouvre : côte à côte sur un ordinateur, l'une puis l'autre sur un téléphone. */
export function Panes({ label, list, isOpen, children }: { label: string; list: ReactNode; isOpen: boolean; children: ReactNode }) {
  return (
    <div className="flex min-h-0 flex-1">
      <section aria-label={label} className={cn('min-h-0 w-full flex-col lg:flex lg:w-[23.5rem] lg:shrink-0 lg:border-r lg:border-line', isOpen ? 'hidden' : 'flex')}>{list}</section>
      <div className={cn('min-h-0 min-w-0 flex-1 flex-col lg:flex', isOpen ? 'flex' : 'hidden')}>{children}</div>
    </div>
  )
}

/** Une vue parmi quelques-unes. */
export const Chip = ({ isOn, onClick, children }: { isOn: boolean; onClick: () => void; children: ReactNode }) => (
  <button type="button" aria-pressed={isOn} onClick={onClick}
    className="min-h-11 rounded-full bg-card px-3.5 text-[13px] font-semibold whitespace-nowrap aria-pressed:bg-primary aria-pressed:text-on-primary lg:min-h-9">{children}</button>
)

export const FIELD = 'min-h-11 w-full min-w-0 rounded-xl border border-line bg-desk px-3 text-base lg:text-sm'
