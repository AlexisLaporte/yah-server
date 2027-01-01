import { type Role, useOpen } from '@/api/queries'
import { cn } from '@/lib/cn'
import { doorSaid } from '@/lib/roles'
import { Button } from './ui/button'

/** Demander l'ouverture d'un agent fermé, et pourquoi yah refuse, dans ses mots. */
export function OpenButton({ role, className, variant }: { role: Role; className?: string; variant?: 'primary' }) {
  const open = useOpen()
  if (!role.canOpen) return null
  return (
    <>
      <Button variant={variant} className={className} aria-label={`Ouvrir ${role.name}`} disabled={open.isPending} onClick={() => open.mutate(role.name)}>Ouvrir</Button>
      {open.error && <p role="alert" className="order-last basis-full text-[13px] whitespace-normal text-fail wrap-anywhere">{open.error.message}</p>}
    </>
  )
}

/** Où en est son ouverture, ce qui l'arrête au démarrage, ou pourquoi il ne s'ouvre pas d'ici. */
export function DoorSaid({ role, className }: { role: Role; className?: string }) {
  const said = doorSaid(role)
  return said && <p role={role.opening ? 'status' : undefined} className={cn('text-[13px] whitespace-normal wrap-anywhere', role.startup ? 'font-semibold text-wait' : 'text-mute', className)}>{said}</p>
}
