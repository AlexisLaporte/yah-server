import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, useSyncExternalStore } from 'react'
import { post } from '@/api/client'
import { Button } from '@/components/ui/button'
import type { WholeTask } from '@/lib/tasks'

// Ce qui est parti ne repart pas avant que la page soit rechargée, d'une liste à la tâche et retour.
const sent = new Set<number>(), watchers = new Set<() => void>()
const watch = (one: () => void) => { watchers.add(one); return () => void watchers.delete(one) }
function mark(id: number, isSent: boolean) {
  if (isSent) sent.add(id)
  else sent.delete(id)
  watchers.forEach(one => one())
}
export const forgetSent = () => sent.clear()

/** Écrire à l'agent de reprendre la tâche, d'un clic ; sa session se rouvre si elle est fermée. À montrer quand `can` contient « resume ». */
export function Resume({ id, subject }: { id: number; subject: string }) {
  const client = useQueryClient(), isSent = useSyncExternalStore(watch, () => sent.has(id)), [refused, setRefused] = useState<string | null>(null)
  const act = useMutation({
    mutationFn: () => post<WholeTask>(`/api/tasks/${id}/resume`, {}),
    onMutate: () => { setRefused(null); mark(id, true) },
    onSuccess: after => client.setQueryData(['task', id], after),
    onError: error => { mark(id, false); setRefused(error.message) },
    onSettled: () => client.invalidateQueries(),
  })
  return (
    <span className="flex shrink-0 flex-col items-end gap-1">
      <Button aria-label={`${isSent ? 'Relancé' : 'Relancer'} : ${subject}`} disabled={isSent} onClick={() => act.mutate()}>{isSent && !act.isPending ? 'Relancé' : 'Relancer'}</Button>
      {refused && <span role="alert" className="max-w-48 text-right text-[13px] text-fail">Rien n'est parti : {refused}</span>}
    </span>
  )
}
