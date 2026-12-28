import type { Turn } from '@/api/direct'
import { clock } from '@/lib/time'
import { Prose } from './Prose'

/** Un tour : ce que la session écrit est mis en forme, ce que la personne a tapé s'affiche tel quel. */
function TurnView({ turn }: { turn: Turn }) {
  if (turn.who === 'step') return <p className="text-[13px] text-mute">{turn.text}</p>
  if (turn.who === 'session') return <Prose text={turn.text} />
  return (
    <div className="flex flex-col items-end gap-0.5">
      <div className="max-w-[85%] rounded-2xl bg-card px-3.5 py-2 wrap-anywhere whitespace-pre-wrap">{turn.text}</div>
      {turn.at != null && <span className="text-xs text-mute">{clock(turn.at)}</span>}
    </div>
  )
}

export function Talk({ turns }: { turns: Turn[] }) {
  return turns.map((turn, index) => <TurnView key={`${turn.at}-${index}`} turn={turn} />)
}
