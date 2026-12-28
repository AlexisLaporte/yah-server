import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useEffect, useState } from 'react'
import { get, post } from '@/api/client'
import type { components } from '@/api/schema'
import { Pending } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import { clock } from '@/lib/time'
import { dayText, sectionsOf, stateText } from '@/lib/todos'

type Todos = components['schemas']['Todos']
export type Todo = components['schemas']['Todo']

const KEY = ['todos'], FIELD = 'min-h-11 rounded-full border border-line bg-desk px-3.5 text-base lg:text-sm'
const DONE = { message: '', date: 'a changé la date', envoyee: "l'a envoyée à une session", prise: "s'en occupe", faite: "l'a faite", abandonnee: "l'a abandonnée", rouverte: "l'a rouverte" }

/** Un geste rend la liste telle qu'elle est après lui. */
function useAct() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ path = '', ...body }: { path?: string; [field: string]: unknown }) => post<Todos>(`/api/todos${path}`, body),
    onSuccess: after => client.setQueryData(KEY, after), onError: () => client.invalidateQueries({ queryKey: KEY }),
  })
}

export function TodoPage() {
  const { data, error } = useQuery({ queryKey: KEY, queryFn: () => get<Todos>('/api/todos'), refetchInterval: 30_000 })
  if (!data) return <Pending error={error} />
  const nameOf = (key: string | null) => (key === data.me ? 'toi' : data.people.find(it => it.key === key)?.name ?? key ?? 'une session')
  const proposed = data.isOwner ? data.todos.filter(it => it.status === 'proposee') : []
  const sections = sectionsOf(data)
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex min-h-12 items-center gap-4 border-b border-line px-4 text-sm text-mute lg:px-5">
        <b className="text-[17px] text-ink">yah</b><b className="text-ink" aria-current="page">À faire</b>
        {data.isOwner && <><a href="/equipe" className="py-3">Équipe</a><a href="/boite" className="py-3">Boîte</a></>}
        <span className="ml-auto">{data.people.find(it => it.key === data.me)?.name}</span>
      </header>
      <main className="mx-auto w-full max-w-[1000px] flex-1 px-4 pt-5 pb-10 lg:px-6">
        <h1 className="mb-4 text-2xl font-bold">À faire</h1>
        {proposed.map(it => <Proposal key={it.id} todo={it} roles={data.roles} from={nameOf(it.author)} />)}
        <Add data={data} />
        {sections.every(it => !it.todos.length) && !data.asked.length && <p className="mt-8 text-mute">Rien à faire. Écris une première chose ci-dessus.</p>}
        {data.asked.length > 0 && (
          <Section title="Des sessions attendent ta réponse" count={data.asked.length}>
            {data.asked.map(it => (
              <li key={it.id} className="border-b border-hair">
                <a href={`/boite/${it.id}`} className="block py-2.5"><span className="block">{it.subject}</span><span className="text-[13px] text-mute">« {it.role} »</span></a>
              </li>
            ))}
          </Section>
        )}
        {sections.filter(it => it.todos.length).map(({ title, todos }) => (
          <Section key={title} title={title} count={todos.length}>
            {todos.map(it => <Row key={it.id} todo={it} data={data} nameOf={nameOf} />)}
          </Section>
        ))}
      </main>
    </div>
  )
}

function Section({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  return (
    <section className="mt-6">
      <h2 className="border-b border-line pb-2 font-bold">{title} <span className="text-[13px] font-normal text-mute">{count}</span></h2>
      <ul>{children}</ul>
    </section>
  )
}

function Problem({ error }: { error: Error | null }) {
  return error && <p role="alert" className="mt-2 text-sm text-fail">{error.message}</p>
}

function Add({ data }: { data: Todos }) {
  const act = useAct(), [title, setTitle] = useState(''), [text, setText] = useState(''), [to, setTo] = useState(data.me), [due, setDue] = useState('')
  const add = () => act.mutate({ title, to, due: due || null, ...(text.trim() ? { text } : {}) }, { onSuccess: () => { setTitle(''); setText(''); setDue('') } })
  return (
    <form className="rounded-2xl border border-line p-2" onSubmit={event => { event.preventDefault(); if (title.trim()) add() }}>
      <div className="flex flex-wrap items-center gap-2">
        <input value={title} onChange={event => setTitle(event.target.value)} maxLength={120} aria-label="Une chose à faire" placeholder="Une chose à faire…"
          className="min-h-11 min-w-[200px] flex-1 bg-transparent px-2 text-base" />
        <select value={to} onChange={event => setTo(event.target.value)} aria-label="Pour qui" className={FIELD}>
          {data.people.map(it => <option key={it.key} value={it.key}>Pour {it.key === data.me ? 'moi' : it.name}</option>)}
          {!data.isOwner && <option value="session">Pour une session</option>}
        </select>
        <input type="date" value={due} min={data.today} onChange={event => setDue(event.target.value)} aria-label="Pour quand" className={FIELD} />
        <Button type="submit" variant="primary" disabled={act.isPending || !title.trim()}>Ajouter</Button>
      </div>
      {(title || text) && (
        <textarea value={text} onChange={event => setText(event.target.value)} rows={2} aria-label="Le détail" placeholder="Le détail, si besoin"
          className="mt-2 field-sizing-content w-full resize-none rounded-xl bg-card px-3 py-2 text-base" />
      )}
      {to === 'session' && <p className="px-2 pt-1 text-[13px] text-mute">{data.people.find(it => it.key === 'personne')?.name} la relit avant qu'elle parte.</p>}
      <Problem error={act.error} />
    </form>
  )
}

/** Ce qu'un membre demande à une session : rien ne part sans un geste. */
function Proposal({ todo, roles, from }: { todo: Todo; roles: string[]; from: string }) {
  const act = useAct(), [role, setRole] = useState('')
  const [text, setText] = useState(() => [todo.title, ...todo.messages.filter(it => it.kind === 'message').map(it => it.text)].join('\n\n'))
  const at = `/${todo.id}`
  return (
    <section className="mb-5 rounded-xl border border-wait p-4">
      <h2 className="font-bold text-wait">{from} demande à une session</h2>
      <p className="text-[13px] text-mute">{todo.due ? `pour le ${dayText(todo.due)} · ` : ''}rien n'est parti</p>
      <textarea value={text} onChange={event => setText(event.target.value)} aria-label="Ce que la session recevra"
        className="my-3 field-sizing-content w-full resize-none rounded-xl bg-card px-3 py-2.5 text-base" />
      <div className="flex flex-wrap gap-2">
        <select value={role} onChange={event => setRole(event.target.value)} aria-label="La session" className={cn(FIELD, 'max-w-full')}>
          <option value="">Quelle session ?</option>
          {roles.map(it => <option key={it}>{it}</option>)}
        </select>
        <Button variant="primary" disabled={!role || !text.trim() || act.isPending} onClick={() => act.mutate({ path: `${at}/send`, role, text })}>Envoyer à la session</Button>
        <Button disabled={act.isPending} onClick={() => act.mutate({ path: `${at}/take` })}>Le faire moi-même</Button>
        <Button disabled={act.isPending} onClick={() => act.mutate({ path: `${at}/close`, status: 'abandonnee' })}>Refuser</Button>
      </div>
      <Problem error={act.error} />
    </section>
  )
}

function Row({ todo, data, nameOf }: { todo: Todo; data: Todos; nameOf: (key: string | null) => string }) {
  const act = useAct(), [isOpen, setIsOpen] = useState(false), [text, setText] = useState('')
  const at = `/${todo.id}`, isClosed = todo.status === 'faite' || todo.status === 'abandonnee'
  const canClose = isClosed || (todo.status === 'ouverte' && (!!todo.assignee || data.isOwner))
  const last = todo.messages.at(-1)?.id ?? todo.id, state = stateText(todo, data.me, nameOf), read = act.mutate
  useEffect(() => { if (isOpen && todo.unread) read({ path: `/${todo.id}/read`, upTo: last }) }, [isOpen, todo.unread, todo.id, last, read])
  const isLate = !isClosed && !!todo.due && todo.due <= data.today
  return (
    <li className="border-b border-hair">
      <div className="flex items-center gap-1">
        <button type="button" disabled={!canClose || act.isPending} aria-label={isClosed ? `Rouvrir « ${todo.title} »` : `« ${todo.title} » est faite`}
          onClick={() => act.mutate(isClosed ? { path: `${at}/reopen` } : { path: `${at}/close`, status: 'faite' })}
          className="-ml-3 flex size-11 shrink-0 items-center justify-center disabled:cursor-default">
          <span className={cn('flex size-5 items-center justify-center rounded-full border-2 border-edge text-xs', !canClose && 'border-dashed', isClosed && 'bg-edge text-desk')}>{todo.status === 'faite' && '✓'}</span>
        </button>
        <button type="button" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)} className="flex min-h-14 min-w-0 flex-1 items-center gap-3 py-2 text-left">
          <span className="min-w-0 flex-1">
            <span className={cn('block break-words', isClosed && 'text-mute line-through', todo.unread > 0 && 'font-bold')}>{todo.title}</span>
            <span className={cn('text-[13px]', state.tone)}>{state.text}</span>
            {todo.unread > 0 && <span className="text-[13px] text-mute"> · nouveau</span>}
          </span>
          {todo.due && <span className={cn('shrink-0 text-[13px]', isLate ? 'font-semibold text-fail' : 'text-mute')}>{dayText(todo.due, data.today)}</span>}
        </button>
      </div>
      {isOpen && (
        <div className="mb-3 ml-8 flex flex-col gap-3">
          {todo.messages.length > 0 && (
            <ol className="flex flex-col gap-2">
              {todo.messages.map(it => (
                <li key={it.id}><span className="text-[13px] text-mute">{nameOf(it.author)} {DONE[it.kind]} · {clock(it.at)}</span>
                  {it.text && it.kind !== 'date' && <p className="break-words whitespace-pre-wrap">{it.text}</p>}</li>
              ))}
            </ol>
          )}
          {todo.thread && <a href={`/demande/${todo.thread}`} className="text-sm font-semibold">Voir la demande à la session ›</a>}
          <form className="flex flex-wrap gap-2" onSubmit={event => { event.preventDefault(); if (text.trim()) act.mutate({ path: `${at}/messages`, text }, { onSuccess: () => setText('') }) }}>
            <textarea value={text} onChange={event => setText(event.target.value)} rows={1} aria-label="Un message" placeholder="Un message"
              className="field-sizing-content min-h-11 min-w-[180px] flex-1 resize-none rounded-[22px] border border-line bg-desk px-4 py-2.5 text-base" />
            <Button type="submit" disabled={!text.trim() || act.isPending}>Écrire</Button>
          </form>
          {!isClosed && (
            <div className="flex flex-wrap items-center gap-2 text-sm text-mute">
              <label className="flex items-center gap-2">Date <input type="date" value={todo.due ?? ''} onChange={event => act.mutate({ path: `${at}/due`, due: event.target.value || null })} className={FIELD} /></label>
              {(canClose || todo.status === 'proposee') && <Button variant="ghost" disabled={act.isPending} onClick={() => act.mutate({ path: `${at}/close`, status: 'abandonnee' })}>Abandonner</Button>}
            </div>
          )}
        </div>
      )}
      <Problem error={act.error} />
    </li>
  )
}
