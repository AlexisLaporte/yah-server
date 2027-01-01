import { useLocation } from 'react-router'
import { Refusal } from '@/api/client'
import { at, PLACE } from '@/lib/place'

/** Pourquoi un geste n'a pas eu lieu. Ouvrir quelque chose à quelqu'un demande une connexion récente : d'ici, elle la refait et revient. */
export function Refused({ error }: { error: Error | null }) {
  const { pathname, search } = useLocation()
  if (!error) return null
  return (
    <p role="alert" className="text-sm text-fail">Rien n'est fait : {error.message}.
      {error instanceof Refusal && error.reason === 'connexion-recente' && <> <a href={at(`/entrer?vers=${encodeURIComponent(PLACE + pathname + search)}`)} className="font-semibold underline underline-offset-2">Me reconnecter</a></>}</p>
  )
}
