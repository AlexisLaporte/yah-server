import { useEffect, useRef, useState } from 'react'
import { placed } from '@/lib/place'

/** Pourquoi rien ne se montre : `lost`, le flux est fermé pour de bon ; les autres viennent de yah ou de la machine. */
export type Why = 'wait' | 'offline' | 'terminal' | 'setting' | 'closed' | 'mask' | 'sign' | 'lost'

/** L'écran ou la conversation d'une session en direct, tant que la page est au premier plan et que `sid` est donné ; la quitter
 * l'arrête. `onData` reçoit chaque changement ; rend pourquoi rien ne se montre, ou null. */
export function useDirect<T>(kind: 'screen' | 'talk', sid: string | undefined, onData: (given: T) => void): Why | null {
  const [why, setWhy] = useState<Why | null>('wait')
  const take = useRef(onData)
  take.current = onData
  useEffect(() => {
    if (sid === undefined) return
    let source: EventSource | undefined
    const close = () => { source?.close(); source = undefined }
    const open = () => {
      close()
      setWhy('wait')
      source = new EventSource(placed(`/api/sessions/${encodeURIComponent(sid)}/${kind}`))
      source.addEventListener(kind, it => { take.current(JSON.parse(it.data) as T); setWhy(null) })
      source.addEventListener('absent', it => setWhy((JSON.parse(it.data) as { why: Why }).why))
      // Une coupure se répare seule ; un refus (session fermée, connexion expirée) ferme le flux pour de bon.
      source.onerror = () => setWhy(source?.readyState === EventSource.CLOSED ? 'lost' : 'wait')
    }
    const turn = () => document.visibilityState === 'visible' ? open() : close()
    turn()
    document.addEventListener('visibilitychange', turn)
    return () => { document.removeEventListener('visibilitychange', turn); close() }
  }, [kind, sid])
  return why
}

export type Frame = { whole: boolean; cols: number; rows: number; cursor: [number, number] | null; lines: Record<string, string> }
/** Un tour : ce que la personne a tapé, ce que la session lui a écrit, ou ce qu'elle a fait, en une ligne. */
export type Turn = { who: 'person' | 'session' | 'step'; text: string; at: number | null }

/** Les derniers échanges, gardés à l'écran pendant une coupure. */
export function useTalk(sid: string | undefined): { turns: Turn[] | null; why: Why | null } {
  const [turns, setTurns] = useState<Turn[] | null>(null)
  const why = useDirect<{ turns: Turn[] }>('talk', sid, given => setTurns(given.turns))
  return { turns, why }
}
