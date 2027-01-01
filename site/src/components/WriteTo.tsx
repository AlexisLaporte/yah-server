import { TaskLink } from '@/components/task/TaskLink'
import { type Role, useWrite } from '@/api/queries'
import { deliverySaid, shortNumber } from '@/lib/roles'
import { Composer } from './Composer'

/** Écrire à un rôle : le message ouvre une demande chez lui. */
export function WriteTo({ role }: { role: Role }) {
  const write = useWrite(role.name)
  if (!role.isKnown) return null
  return (
    <>
      {write.data && <p role="status" className="px-4 pb-2 text-[13px] text-mute lg:px-6">Envoyé : c'est la tâche <TaskLink id={write.data.id} className="font-semibold underline">{shortNumber(write.data.id)}</TaskLink>. La réponse arrivera dans « Pour moi ».</p>}
      <Composer key={role.name} place={role.name} label={`Écrire à ${role.name}`} hint={deliverySaid(role)} isBusy={write.isPending} error={write.error} onSend={text => write.mutateAsync(text)} />
    </>
  )
}
