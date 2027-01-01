import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { at, hasScreens } from '@/lib/place'

/** Vers une tâche. Écrans éteints, c'est la page du serveur qui répond (`/demande/…`, ou `/boite/…` pour un échange reçu). */
export function TaskLink({ id, old = 'demande', className, children }: { id: number; old?: 'demande' | 'boite'; className?: string; children: ReactNode }) {
  return hasScreens() ? <Link to={`/taches/${id}`} className={className}>{children}</Link> : <a href={at(`/${old}/${id}`)} className={className}>{children}</a>
}
