import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { placed } from '@/lib/place'

const AGAIN_MS = 10_000

/** Le direct : yah dit que quelque chose a changé, et ce qui est montré se relit. Un téléphone coupe tout en veille : à la
 * reconnexion et au retour au premier plan, tout se relit aussi. */
export function useLive() {
  const client = useQueryClient()
  useEffect(() => {
    let source: EventSource | undefined, timer: ReturnType<typeof setTimeout> | undefined
    const refresh = () => void client.invalidateQueries({ predicate: one => one.queryKey[0] !== 'talk' && one.queryKey[0] !== 'flow' }, { cancelRefetch: false })
    const open = () => {
      clearTimeout(timer)
      source?.close()
      source = new EventSource(placed('/api/live'))
      source.onopen = refresh
      source.onmessage = refresh
      // Une coupure se répare seule ; un refus ferme le flux pour de bon.
      source.onerror = () => {
        if (source?.readyState === EventSource.CLOSED) timer = setTimeout(open, AGAIN_MS)
      }
    }
    const back = () => {
      if (document.visibilityState === 'visible' && source?.readyState !== EventSource.OPEN) open()
    }
    open()
    document.addEventListener('visibilitychange', back)
    return () => {
      document.removeEventListener('visibilitychange', back)
      clearTimeout(timer)
      source?.close()
    }
  }, [client])
}
