import { TaskLink } from '@/components/task/TaskLink'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type MouseEvent, type ReactNode, useEffect, useState } from 'react'
import { get, post } from '@/api/client'
import { awaitedOf, type EnteredTask, useEntered } from '@/api/queries'
import type { components } from '@/api/schema'
import { type Act, Decision, Halted, Notice, Screens } from '@/components/Awaiting'
import { Awaited } from '@/components/Awaited'
import { Confided } from '@/components/Confided'
import { EnteredGroups } from '@/components/EnteredGroups'
import { Messages } from '@/components/Messages'
import { Panes } from '@/components/Panes'
import { TaskView } from '@/components/task/TaskView'
import { at, hasSide, hasSuite, PLACE } from '@/lib/place'
import { Frame, Pending } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { cn } from '@/lib/cn'
import { clock } from '@/lib/time'
import { dayText, isNewcomer, listsOf, stateText } from '@/lib/todos'

type Todos = components['schemas']['Todos']
export type Todo = components['schemas']['Todo']

const KEY = ['todos'], FIELD = 'min-h-11 rounded-full border border-line bg-desk px-3.5 text-base lg:text-sm'
const DONE = { message: '', date: 'a changé la date', envoyee: "l'a envoyée à une session", prise: "s'en occupe", faite: "l'a faite", abandonnee: "l'a abandonnée", rouverte: "l'a rouverte" }

/** Ce qu'une page de demande vient de faire, avant de revenir ici (yah/routes/boite.py). */
const SAID: Record<string, string> = { reponse: "Réponse envoyée à l'agent.", message: "Message envoyé à l'agent.", close: "Fermée sans réponse : l'agent le sait.", fini: "C'est fait : l'agent le sait.", rendre: "Rendue à l'agent : il la fait seul.", ranger: "C'est noté.", rouvrir: "Envoyé à l'agent.", lu: 'Marqué lu.' }

function cameFrom(params: URLSearchParams): Act | null {
  const said = SAID[params.get('ok') ?? ''], id = Number(params.get('n'))
  return said && Number.isInteger(id) && id > 0 ? { id, said } : null
}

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
  const entered = useEntered(!!data?.hasProjects), [params, setParams] = useSearchParams()
  const [act, setAct] = useState<Act | null>(() => cameFrom(params))
  const close = () => { setAct(null); setParams({}, { replace: true }) }
  const navigate = useNavigate(), current = Number(useParams().number ?? 0)
  // Sa page d'une tâche s'ouvre à côté de la liste, sans recharger ; ouverte dans un autre onglet, l'adresse reste la sienne.
  const openBeside = (event: MouseEvent) => {
    const found = (hasSide() ? /^\/(?:boite|demande|taches)\/(\d+)$/ : /^\/(?:boite|demande)\/(\d+)$/).exec((event.target as Element).closest('a')?.getAttribute('href')?.slice(PLACE.length) ?? '')
    if (!found || !hasSuite() || !data?.isOwner || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return
    event.preventDefault()
    navigate(`/a-faire/${found[1]}`)
  }
  // Avec le menu de côté, sur un grand écran, la première question ou tâche confiée s'ouvre d'elle-même.
  const first = hasSide() && data?.isOwner ? data.awaiting.asked[0]?.id ?? data.awaiting.tasks[0]?.id : undefined
  useEffect(() => { if (!current && first && window.matchMedia('(min-width: 64rem)').matches) navigate(`/a-faire/${first}`, { replace: true }) }, [current, first, navigate])
  // Accueillir quelqu'un qui a déjà un groupe le perdrait : la page attend de le savoir.
  if (!data || (isNewcomer(data) && entered.isPending)) return <Pending error={error} />
  const nameOf = (key: string | null) => (key === data.me ? 'toi' : data.people.find(it => it.key === key)?.name ?? key ?? 'une session')
  const name = data.people.find(it => it.key === data.me)?.name, { asked, tasks, screens, stopped, toRead, putOff, readTo } = data.awaiting
  const proposed = data.isOwner ? data.todos.filter(it => it.status === 'proposee') : []
  const { mine, expected, done } = listsOf(data)
  const given = (entered.data?.entered ?? []).flatMap(it => it.tasks.map(task => ({ ...task, group: it.group, href: it.href })))
  const awaited = awaitedOf(entered.data)
  const isNew = isNewcomer(data) && !entered.error && !entered.data?.entered.length
  const toDecide = asked.length + screens.length + proposed.length, toDo = tasks.length + mine.length + given.length
  const list = (title: string, todos: Todo[]) => todos.length > 0 && (
    <Section title={title} count={todos.length}>{todos.map(it => <Row key={it.id} todo={it} data={data} nameOf={nameOf} />)}</Section>
  )
  return (
    <Frame current="/a-faire" count={data.waiting + given.length} name={name} hasAccount={data.hasProjects} isMember={!data.isOwner}>
      <title>Pour moi · yah</title>
      <Beside current={current} today={data.today}>
      <div className="flex-1 overflow-y-auto" onClickCapture={openBeside}><div className="mx-auto w-full max-w-[820px] px-4 pt-5 pb-10 lg:px-6 lg:pt-7">
        {isNew ? <>{awaited.length > 0 ? <Joined name={name} names={awaited} /> : <Welcome />}<Add data={data} /></> : (
          <>
            <h1 className="text-2xl font-bold tracking-tight">Bonjour {name}</h1>
            <nav aria-label="Sur cette page" className={cn('mt-3 mb-4 grid grid-cols-3 gap-2', !hasSide() && 'sm:flex sm:flex-wrap')}>
              <Jump to="decider" title="À décider" count={toDecide} /><Jump to="faire" title="À faire" count={toDo} />{data.isOwner && <Jump to="messages" title="Messages" count={toRead.length} />}
            </nav>
            {/* Elle a déjà noté une chose : elle n'est plus accueillie, mais attend toujours d'entrer quelque part. */}
            {awaited.length > 0 && !data.roles.length && <Awaited names={awaited} />}
            {/* Sans agents à elle, ces groupes sont tout ce qu'elle a : ils passent devant ses listes vides. */}
            {!data.roles.length && <EnteredGroups found={entered} />}
            {data.awaiting.isPaused && <p role="status" className="mb-3 rounded-xl bg-halt px-4 py-2.5 text-sm"><b className="text-fail">Tes agents sont en pause</b> : aucun message ne leur parvient. <a href={at('/reglages')} className="font-semibold underline underline-offset-2">Reprendre</a></p>}
            {(data.isOwner || toDecide > 0) && (
              <Part id="decider" title="À décider" count={toDecide} hint={toDecide ? "Choisis une réponse : elle part à l'agent." : 'Aucune question.'}>
                {asked.map(it => <Decision key={it.id} asked={it} onAct={setAct} isOpen={it.id === current} />)}
                <Screens screens={screens} />
                {proposed.map(it => <Proposal key={it.id} todo={it} roles={data.roles} from={nameOf(it.author)} />)}
              </Part>
            )}
            <Part id="faire" title="À faire" count={toDo} hint={tasks.length ? "Ce qu'on te confie, puis tes autres tâches." : toDo || entered.error ? undefined : "Rien pour l'instant."}>
              {tasks.map(it => <Confided key={it.id} task={it} today={data.today} onAct={setAct} isOpen={it.id === current} />)}
              <ul className={cn(tasks.length > 0 && 'mt-3')}>
                {given.map(it => <Given key={`${it.href}-${it.id}`} task={it} today={data.today} />)}
                {mine.map(it => <Row key={it.id} todo={it} data={data} nameOf={nameOf} />)}
              </ul>
              <div className="mt-3"><Add data={data} /></div>
            </Part>
            {data.isOwner && <Part id="messages" title="Messages" count={toRead.length} hint="À lire, rien à faire."><Messages news={toRead} upTo={readTo} /></Part>}
            <Halted stopped={stopped} today={data.today} />
            {putOff.length > 0 && (
              <Section title="Plus tard" count={putOff.length}>{putOff.map(it => (
                <li key={it.id} className="border-b border-hair">
                  <TaskLink id={it.id} old="boite" className="flex min-h-14 items-center gap-3 py-2 hover:underline">
                    <span className="min-w-0 flex-1"><span className="block wrap-anywhere">{it.subject}</span>{it.role && <span className="text-[13px] text-mute">{it.role}</span>}</span>
                    <span className="shrink-0 text-[13px] text-mute">{dayText(it.returnsOn, data.today)}</span>
                  </TaskLink>
                </li>
              ))}</Section>
            )}
            {list("J'attends", expected)}
            {list('Fini cette semaine', done)}
            {data.roles.length > 0 && <div className="mt-7"><EnteredGroups found={entered} /></div>}
          </>
        )}
        {data.isOwner && !isNew && <a href={at('/reglages')} className="inline-flex min-h-11 items-center text-sm font-semibold hover:underline">Notifications, pause et réglages ›</a>}
        {act && <Notice key={act.id} act={act} onClose={close} />}
      </div></div>
      </Beside>
    </Frame>
  )
}

/** La liste seule, ou avec la tâche ouverte à côté d'elle ; au téléphone, la tâche prend sa place. */
function Beside({ current, today, children }: { current: number; today: string; children: ReactNode }) {
  if (!current && !hasSide()) return children
  return (
    <Panes label="Pour moi" isOpen={current > 0} list={<div className="flex min-h-0 flex-1 flex-col">{children}</div>}>
      {current > 0 ? <TaskView id={current} today={today} search="" back={{ to: '/a-faire', said: 'Pour moi' }} /> : <p className="m-auto p-8 text-mute">Choisis une ligne à gauche.</p>}
    </Panes>
  )
}

/** Une tâche qu'on lui a confiée dans le groupe d'une autre personne : elle s'ouvre dans ce groupe. */
const Given = ({ task, today }: { task: EnteredTask & { group: string; href: string }; today: string }) => (
  <li className="border-b border-hair">
    <a href={task.href} className="flex min-h-14 items-center gap-3 py-2 hover:underline">
      <span className="min-w-0 flex-1"><span className="block wrap-anywhere">{task.title}</span><span className="text-[13px] text-mute">{task.group}{task.isUrgent && <b className="text-fail"> · urgent</b>}</span></span>
      {task.due && <span className={cn('shrink-0 text-[13px]', task.due <= today ? 'font-semibold text-fail' : 'text-mute')}>{dayText(task.due, today)}</span>}
    </a>
  </li>
)

const Step = ({ title, text, children }: { title: string; text: string; children?: ReactNode }) => (
  <section className="border-b border-hair py-4"><h2 className="font-bold">{title}</h2><p className="mt-0.5 text-mute">{text}</p>{children}</section>
)

const CodeForm = ({ variant }: { variant: 'primary' | 'outline' }) => (
  <form method="post" action={at('/personnes/rejoindre')} className="mt-3 flex flex-wrap gap-2">
    <input name="code" required autoComplete="off" autoCapitalize="none" spellCheck={false} aria-label="Code reçu" placeholder="xxxx-xxxx-xxxx" className={cn(FIELD, 'w-56')} />
    <Button type="submit" variant={variant}>Rejoindre</Button>
  </form>
)

/** Son code a marché, et aucun groupe ne lui est encore ouvert. */
const Joined = ({ name, names }: { name?: string; names: string[] }) => (
  <div className="mb-8">
    <h1 className="mb-4 text-2xl font-bold tracking-tight">Bonjour {name}</h1>
    <Awaited names={names} />
    <details className="mt-2"><summary className="flex min-h-11 cursor-pointer items-center text-sm text-mute">J'ai un autre code ›</summary><CodeForm variant="outline" /></details>
    <h2 className="mt-5 mb-2 font-bold">En attendant, note une chose à faire</h2>
  </div>
)

/** L'accueil d'un compte neuf : rien n'oblige à relier une machine. */
function Welcome() {
  return (
    <div className="mb-8">
      <h1 className="text-2xl font-bold">Bienvenue sur yah</h1>
      <p className="mt-1 text-mute">yah réunit des personnes et des agents IA autour d'une même liste de tâches.</p>
      <Step title="Rejoindre quelqu'un" text="On t'a donné un code ? Entre-le ici. Rien à installer.">
        <CodeForm variant="primary" />
      </Step>
      <Step title="Créer un groupe" text="Une même liste de tâches, pour toi et les personnes à qui tu es lié.">
        <Button asChild className="mt-3"><a href={at('/projets')}>Créer un groupe</a></Button>
      </Step>
      <Step title="Faire travailler des agents" text="Il faut Claude Code sur une machine. La relier ne se fait pas encore depuis cette page : demande à la personne qui t'a invité." />
      <h2 className="mt-7 mb-2 font-bold">Ou note une première chose à faire</h2>
    </div>
  )
}

const Jump = ({ to, title, count }: { to: string; title: string; count: number }) => (
  <a href={`#${to}`} className={cn('flex min-h-14 flex-col justify-center rounded-xl bg-card px-3 text-sm', !hasSide() && 'sm:min-w-32')}><b className="text-lg leading-tight">{count}</b>{title}</a>
)

/** Une des trois parties de la page, que son compte en tête résume. */
function Part({ id, title, count, hint, children }: { id: string; title: string; count: number; hint?: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-t`} className="scroll-mt-3 pt-6">
      <h2 id={`${id}-t`} className="text-xl font-bold">{title} <span className="text-base font-normal text-mute">{count}</span></h2>
      {hint && <p className="text-sm text-mute">{hint}</p>}
      {children}
    </section>
  )
}

function Section({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  return (
    <section className="mt-7">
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
  const own = `/${todo.id}`
  return (
    <section className="mt-3 rounded-2xl border border-wait-dot p-4 lg:px-5">
      <h2 className="font-bold text-wait">{from} demande à une session</h2>
      <p className="text-[13px] text-mute">{todo.due ? `pour le ${dayText(todo.due)} · ` : ''}rien n'est parti</p>
      <textarea value={text} onChange={event => setText(event.target.value)} aria-label="Ce que la session recevra"
        className="my-3 field-sizing-content w-full resize-none rounded-xl bg-card px-3 py-2.5 text-base" />
      <div className="flex flex-wrap gap-2">
        <select value={role} onChange={event => setRole(event.target.value)} aria-label="La session" className={cn(FIELD, 'max-w-full')}>
          <option value="">Quelle session ?</option>
          {roles.map(it => <option key={it}>{it}</option>)}
        </select>
        <Button variant="primary" disabled={!role || !text.trim() || act.isPending} onClick={() => act.mutate({ path: `${own}/send`, role, text })}>Envoyer à la session</Button>
        <Button disabled={act.isPending} onClick={() => act.mutate({ path: `${own}/take` })}>Le faire moi-même</Button>
        <Button disabled={act.isPending} onClick={() => act.mutate({ path: `${own}/close`, status: 'abandonnee' })}>Refuser</Button>
      </div>
      <Problem error={act.error} />
    </section>
  )
}

function Row({ todo, data, nameOf }: { todo: Todo; data: Todos; nameOf: (key: string | null) => string }) {
  const act = useAct(), [isOpen, setIsOpen] = useState(false), [text, setText] = useState('')
  const own = `/${todo.id}`, isClosed = todo.status === 'faite' || todo.status === 'abandonnee'
  const canClose = isClosed || (todo.status === 'ouverte' && (!!todo.assignee || data.isOwner))
  const last = todo.messages.at(-1)?.id ?? todo.id, state = stateText(todo, data.me, nameOf), read = act.mutate
  useEffect(() => { if (isOpen && todo.unread) read({ path: `/${todo.id}/read`, upTo: last }) }, [isOpen, todo.unread, todo.id, last, read])
  const isLate = !isClosed && !!todo.due && todo.due <= data.today
  return (
    <li className="border-b border-hair">
      <div className="flex items-center gap-1">
        <button type="button" disabled={!canClose || act.isPending} aria-label={isClosed ? `Rouvrir « ${todo.title} »` : `« ${todo.title} » est faite`}
          onClick={() => act.mutate(isClosed ? { path: `${own}/reopen` } : { path: `${own}/close`, status: 'faite' })}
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
                <li key={it.id}><span className="text-[13px] text-mute">{nameOf(it.author)}{it.byAssistant && ', par son assistant'} {DONE[it.kind]} · {clock(it.at)}</span>
                  {it.text && it.kind !== 'date' && <p className="break-words whitespace-pre-wrap">{it.text}</p>}</li>
              ))}
            </ol>
          )}
          {todo.thread && <TaskLink id={todo.thread} className="text-sm font-semibold">Voir la demande à la session ›</TaskLink>}
          <form className="flex flex-wrap gap-2" onSubmit={event => { event.preventDefault(); if (text.trim()) act.mutate({ path: `${own}/messages`, text }, { onSuccess: () => setText('') }) }}>
            <textarea value={text} onChange={event => setText(event.target.value)} rows={1} aria-label="Un message" placeholder="Un message"
              className="field-sizing-content min-h-11 min-w-[180px] flex-1 resize-none rounded-[22px] border border-line bg-desk px-4 py-2.5 text-base" />
            <Button type="submit" disabled={!text.trim() || act.isPending}>Écrire</Button>
          </form>
          {!isClosed && (
            <div className="flex flex-wrap items-center gap-2 text-sm text-mute">
              <label className="flex items-center gap-2">Date <input type="date" value={todo.due ?? ''} onChange={event => act.mutate({ path: `${own}/due`, due: event.target.value || null })} className={FIELD} /></label>
              {(canClose || todo.status === 'proposee') && <Button variant="ghost" disabled={act.isPending} onClick={() => act.mutate({ path: `${own}/close`, status: 'abandonnee' })}>Abandonner</Button>}
            </div>
          )}
        </div>
      )}
      <Problem error={act.error} />
    </li>
  )
}
