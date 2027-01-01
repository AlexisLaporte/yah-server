import { useEffect, useState } from 'react'
import { Refusal } from '@/api/client'
import { type Members, useInvite, useMembersAct } from '@/api/members'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { INVITES } from '@/lib/invites'
import { PLACE } from '@/lib/place'
import { dayText } from '@/lib/todos'
import { Grants } from './Grants'

/** Sans refus net du serveur, l'invitation a pu partir. */
const isUnsure = (error: Error | null) => !!error && !(error instanceof Refusal && error.status < 500)

/** Inviter par e-mail quelqu'un qui n'est pas encore lié. L'adresse tapée survit au détour par la connexion récente ;
 * le lien, lui, ne s'écrit nulle part : il ne se montre qu'ici, une fois. Il fait entrer comme intervenant. */
export function Invite({ group }: { group: string }) {
  const key = `${INVITES}${PLACE}:${group}`
  const [draft, setDraft] = useState(() => sessionStorage.getItem(key))
  const invite = useInvite(), [isCopied, setIsCopied] = useState(false), made = invite.data
  useEffect(() => { if (draft !== null) sessionStorage.setItem(key, draft); else sessionStorage.removeItem(key) }, [key, draft])
  const close = () => { setDraft(null); setIsCopied(false); invite.reset() }
  if (made) return (
    <div className="flex w-full flex-col gap-3 rounded-2xl border border-line p-3.5 text-sm">
      <p>Envoie ce lien à <b className="wrap-anywhere">{invite.variables?.address}</b>. yah ne l'envoie pas. <b>Envoie-le par un autre moyen que cette adresse e-mail</b>, un message sur son téléphone par exemple.</p>
      <p className="select-all rounded-xl bg-card px-3.5 py-3 font-mono wrap-anywhere">{made.link}</p>
      <p className="text-mute">Il marche jusqu'au {dayText(made.until)}, une seule fois, et pour cette adresse seulement. Il ne sera plus montré.</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" onClick={() => navigator.clipboard.writeText(made.link).then(() => setIsCopied(true))}>Copier le lien</Button>
        <Button variant="ghost" onClick={close}>Fermer</Button>
        {isCopied && <span role="status">Copié</span>}
      </div>
    </div>
  )
  if (draft === null) return <Button className="self-start" onClick={() => setDraft('')}>Inviter par e-mail</Button>
  return (
    <form className="flex w-full flex-col gap-3 rounded-2xl border border-line p-3.5"
      onSubmit={event => { event.preventDefault(); invite.mutate({ group, address: draft }, { onSuccess: () => setDraft(null) }) }}>
      <label className="flex flex-col gap-1 text-[13px] font-semibold">Son adresse e-mail
        <input type="email" required maxLength={254} autoComplete="off" value={draft} onChange={event => setDraft(event.target.value)} className={`${FIELD} font-normal`} />
      </label>
      <Grants names={['Cette personne']} place="intervenant" group={group} since="de son arrivée" />
      <div className="flex flex-wrap gap-2"><Button type="submit" variant="primary" disabled={invite.isPending}>Inviter</Button><Button variant="ghost" onClick={close}>Annuler</Button></div>
      {isUnsure(invite.error) ? <p role="alert" className="text-sm text-fail">La réponse n'est pas arrivée : recommence, la nouvelle invitation remplace l'ancienne.</p> : <Refused error={invite.error} />}
    </form>
  )
}

/** Les invitations de ce groupe que personne n'a encore acceptées. */
export function Invitations({ invited, today }: { invited: Members['invited']; today: string }) {
  const act = useMembersAct()
  if (!invited.length) return null
  return (
    <div>
      <h3 className="border-b border-line pb-1.5 text-[13px] font-bold">Invitations en cours</h3>
      <ul>{invited.map(one => (
        <li key={one.id} className="flex min-h-14 flex-wrap items-center gap-x-3 border-b border-hair py-2">
          <span className="min-w-0 flex-1"><b className="block wrap-anywhere">{one.address}</b><span className="text-[13px] text-mute">jusqu'au {dayText(one.expiresAt, today)}</span></span>
          <button type="button" disabled={act.isPending} onClick={() => act.mutate({ to: 'annuler', id: one.id })} aria-label={`Annuler l'invitation de ${one.address}`} className="min-h-11 text-sm font-semibold text-fail hover:underline">Annuler</button>
        </li>
      ))}</ul>
      <Refused error={act.error} />
    </div>
  )
}
