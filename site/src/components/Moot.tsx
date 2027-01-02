import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'

/** La tâche n'a plus d'objet : elle se ferme sans réponse. */
export function Moot({ isBusy, onClick, className }: { isBusy: boolean; onClick: () => void; className?: string }) {
  return (
    <Button disabled={isBusy} onClick={onClick} className={cn('flex-col gap-0 py-1 leading-tight', className)}>
      Plus la peine
      <span className="text-[11px] font-normal whitespace-normal text-mute">la tâche s'arrête, l'agent le sait</span>
    </Button>
  )
}
