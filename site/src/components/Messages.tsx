import { TaskLink } from '@/components/task/TaskLink'
import { useState } from 'react'
import { useEarlierNews, useReadNews } from '@/api/queries'
import type { components } from '@/api/schema'
import { clock } from '@/lib/time'
import { dayText } from '@/lib/todos'
import { Agent, Problem } from './Awaiting'
import { Button } from './ui/button'

type News = components['schemas']['ToRead']
const SHOWN = 5
const KINDS: Record<News['kind'], string> = { info: 'Message', reply: 'Réponse à ta demande', result: 'Résultat de ta demande', other: "Suite d'un échange" }

const Message = ({ it, isRead = false }: { it: News; isRead?: boolean }) => (
  <li className="border-b border-hair py-3">
    <p className="text-[13px] text-mute">{isRead ? KINDS[it.kind] : <b className="text-ink">{KINDS[it.kind]}</b>} · {clock(it.at)}{it.returnsOn && ` · à faire ${dayText(it.returnsOn)}, rien avant`}</p>
    <TaskLink id={it.id} old="boite" className={`mt-0.5 block wrap-anywhere hover:underline ${isRead ? '' : 'font-semibold'}`}>{it.subject}</TaskLink>
    {it.text && !isRead && <p className="line-clamp-3 max-w-[70ch] wrap-anywhere whitespace-pre-line text-mute">{it.text}</p>}
    <p className="mt-1.5"><Agent name={it.role} /></p>
  </li>
)

/** Ce que ses agents lui disent sans rien demander, puis ce qu'elle a déjà lu. */
export function Messages({ news, upTo }: { news: News[]; upTo: number }) {
  const read = useReadNews(), [isWhole, setIsWhole] = useState(false), [isOpen, setIsOpen] = useState(false)
  const earlier = useEarlierNews(isOpen), more = news.length - SHOWN
  return (
    <>
      {news.length > 0 ? <ul>{(isWhole ? news : news.slice(0, SHOWN)).map(it => <Message key={it.id} it={it} />)}</ul> : <p className="py-3 text-mute">Aucun message à lire.</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        {!isWhole && more > 0 && <Button onClick={() => setIsWhole(true)}>Voir {more > 1 ? `les ${more} autres` : "l'autre"}</Button>}
        {news.length > 0 && <Button disabled={read.isPending} onClick={() => read.mutate(upTo)}>Tout marquer lu</Button>}
        <Button variant="ghost" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>{isOpen ? 'Cacher les messages lus' : 'Messages déjà lus'}</Button>
      </div>
      <Problem error={read.error ?? earlier.error} />
      {isOpen && earlier.data && (earlier.data.length ? <ul aria-label="Messages déjà lus" className="mt-2 border-t border-line">{earlier.data.map(it => <Message key={it.id} it={it} isRead />)}</ul>
        : <p className="py-3 text-mute">Aucun message lu.</p>)}
    </>
  )
}
