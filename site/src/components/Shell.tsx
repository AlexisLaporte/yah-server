import type { ReactNode } from 'react'
import { useTeam } from '@/api/queries'
import { cn } from '@/lib/cn'

// Équipe est ici ; les autres pages sont encore rendues par le serveur (yah/ui*.py).
const PAGES = [['À faire', '/a-faire'], ['Équipe', '/equipe'], ['Tâches', '/taches'], ['Boîte', '/boite'], ['Historique', '/historique']] as const

function Links({ className }: { className: string }) {
  const count = useTeam().data?.awaiting.length ?? 0
  return PAGES.map(([name, href]) => (
    <a key={href} href={href} aria-current={href === '/equipe' ? 'page' : undefined}
      className={cn('flex items-center justify-center gap-1.5 text-sm text-mute aria-[current]:font-bold aria-[current]:text-ink', className)}>
      {name}
      {href === '/boite' && count > 0 && (
        <span className="flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-primary px-1 text-[11px] font-bold text-on-primary">{count}</span>
      )}
    </a>
  ))
}

/** Le cadre des pages. Sur un téléphone, une conversation prend tout l'écran. */
export function Shell({ children, isConversation = false }: { children: ReactNode; isConversation?: boolean }) {
  return (
    <div className="flex h-dvh flex-col pt-[env(safe-area-inset-top)]">
      <header className="hidden items-center gap-5 border-b border-line px-5 lg:flex">
        <a href="/equipe" className="text-[17px] font-bold">yah</a>
        <nav aria-label="Pages" className="flex flex-1 gap-5"><Links className="min-h-12" /></nav>
        <form action="/edit" className="py-1.5">
          <input name="q" type="search" aria-label="Chercher une tâche ou un texte" placeholder="Chercher une tâche ou un texte"
            className="h-9 w-72 rounded-full border border-line bg-desk px-3.5 text-sm" />
        </form>
      </header>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col">{children}</main>
      {!isConversation && (
        <nav aria-label="Pages" className="grid grid-cols-5 border-t border-line pb-[env(safe-area-inset-bottom)] lg:hidden"><Links className="min-h-13" /></nav>
      )}
    </div>
  )
}

/** Ce qui se montre à la place d'une donnée pas encore là, ou qui n'a pas pu être lue. */
export function Pending({ error }: { error: Error | null }) {
  return <p role={error ? 'alert' : undefined} className={cn('p-6 text-center', error ? 'text-fail' : 'text-mute')}>{error ? `yah ne répond pas : ${error.message}` : 'Un instant…'}</p>
}
