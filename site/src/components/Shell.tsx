import { Refusal } from '@/api/client'
import type { ReactNode } from 'react'
import { useEntered, useTeam } from '@/api/queries'
import { cn } from '@/lib/cn'
import { Orgs } from './Orgs'
import { at, hasEnd, hasScreens, hasSide, hasSuite, PLACE } from '@/lib/place'
import { Side } from './Side'

// Le même menu que les pages rendues par le serveur (yah/ui.py, bar).
const PAGES = [['Pour moi', '/a-faire'], ['Groupes', '/equipe'], ['Activité', '/historique']] as const
// Celui des nouveaux écrans.
const PLACES = [['Pour moi', '/a-faire'], ['Agents', '/equipe'], ['Tâches', '/taches'], ['Groupes', '/groupe']] as const
type Page = (typeof PAGES | typeof PLACES)[number][1]

type Given = { current: Page | null; count: number; name?: string; hasAccount: boolean; isMember?: boolean; isConversation?: boolean; isGuest?: boolean; children: ReactNode }

/** Le cadre de toutes les pages. Un membre n'a que « Pour moi ». Sur un téléphone, le menu est en bas et une conversation prend tout l'écran. */
export function Frame({ current, count, name, hasAccount, isMember = false, isConversation = false, isGuest = false, children }: Given) {
  const links = (className: string) => (hasScreens() ? PLACES : PAGES).filter(([, href]) => !isMember || href === '/a-faire').map(([said, href]) => (
    <a key={href} href={at(href)} aria-current={href === current ? 'page' : undefined}
      className={cn('flex items-center justify-center gap-1 text-sm whitespace-nowrap text-mute lg:gap-1.5 aria-[current]:font-bold aria-[current]:text-ink', className)}>
      {said}
      {href === '/a-faire' && count > 0 && (
        <span className="flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-primary px-1 text-[11px] font-bold text-on-primary">{count}</span>
      )}
    </a>
  ))
  // Sur un grand écran, le menu passe à gauche et la barre du haut s'efface.
  const isSide = hasSide() && !isMember && !isGuest
  return (
    <div className={cn('flex h-dvh flex-col pt-[env(safe-area-inset-top)]', isSide && 'lg:flex-row')}>
      {isSide && <Side current={current} count={count} name={name} hasAccount={hasAccount} />}
      <header className={cn('items-center gap-3 border-b border-line px-4 lg:gap-5 lg:px-5', isSide ? 'lg:hidden' : 'lg:flex', isConversation ? 'hidden' : 'flex')}>
        <a href={at(isGuest ? '/groupes' : '/a-faire')} className="flex min-h-12 items-center text-[17px] font-bold">yah</a>
        {!isGuest && <nav aria-label="Pages" className="hidden gap-5 lg:flex">{links('min-h-12')}</nav>}
        {hasSuite() && !isMember && !isGuest && <Orgs />}
        {/* Page du serveur, la recherche ne répond pas sous le préfixe d'une organisation ; celle de l'application, si. */}
        {isMember || isGuest || (PLACE && !hasEnd()) ? <span className="flex-1" /> : (
          <form action={at(hasEnd() ? '/recherche' : '/edit')} className="flex flex-1 justify-end py-1.5">
            <input name="q" type="search" aria-label="Chercher une tâche ou un texte" placeholder="Chercher"
              className="h-9 w-full max-w-72 min-w-0 rounded-full border border-line bg-desk px-3.5 text-base lg:text-sm" />
          </form>
        )}
        {name && (isMember ? <span className="text-sm text-mute">{name}</span>
          : <a href={at(hasAccount || isGuest ? '/compte' : '/reglages')} className="flex min-h-11 items-center text-sm text-mute hover:text-ink">{name}</a>)}
      </header>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col">{children}</main>
      {!isConversation && !isMember && !isGuest && (
        <nav aria-label="Pages" className="grid auto-cols-fr grid-flow-col border-t border-line pb-[env(safe-area-inset-bottom)] lg:hidden">{links('min-h-13')}</nav>
      )}
    </div>
  )
}

/** Le cadre des pages de groupes. */
export function Shell({ children, isConversation, current = '/equipe' }: { children: ReactNode; isConversation?: boolean; current?: Page | null }) {
  const team = useTeam().data, entered = useEntered(!!team?.hasAccount).data?.entered ?? []
  return <Frame current={current} count={(team?.waiting ?? 0) + entered.reduce((sum, it) => sum + it.tasks.length, 0)} name={team?.person} hasAccount={!!team?.hasAccount} isConversation={isConversation}>{children}</Frame>
}

/** Ce qui se montre à la place d'une donnée pas encore là, ou qui n'a pas pu être lue. */
export function Pending({ error }: { error: Error | null }) {
  return <p role={error ? 'alert' : undefined} className={cn('p-6 text-center', error ? 'text-fail' : 'text-mute')}>{error ? `${error instanceof Refusal && error.status === 404 ? 'Rien à cette adresse' : 'yah ne répond pas'} : ${error.message}` : 'Un instant…'}</p>
}
