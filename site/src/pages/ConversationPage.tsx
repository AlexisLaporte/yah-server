import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { useTalk, type Why } from '@/api/direct'
import { type RolePage, useRole } from '@/api/queries'
import { QuestionCard } from '@/components/Questions'
import { RoleHead } from '@/components/RoleHead'
import { Pending, Shell } from '@/components/Shell'
import { Talk } from '@/components/Talk'
import { WriteTo } from '@/components/WriteTo'
import { AgentPanes } from '@/components/agent/AgentPanes'

const NEAR_PX = 80
// Une machine sans liaison ouverte envoie en moins de 15 s. Passé ce temps, elle ne l'envoie pas.
const SILENT_MS = 15_000

/** Pourquoi la conversation n'est pas là. */
function missing(why: Why | null, isLate: boolean, machine: string, project: string | null): string {
  const whose = project ? `le groupe « ${project} »` : 'cette session'
  if (why === 'setting') return `Les conversations ne sont pas activées sur ${machine} pour ${whose}.`
  if (why === 'closed') return "Cette session s'est fermée."
  if (why === 'sign') return "La session n'a pas pu montrer que sa conversation est regardée : elle n'est pas envoyée."
  if (why === 'lost') return "La conversation s'est arrêtée : la session s'est fermée, ou ta connexion a expiré."
  return isLate ? `${machine} n'envoie pas la conversation : elle n'y est sans doute pas activée pour ${whose}.` : `J'attends la conversation de ${machine}…`
}

function Conversation({ page }: { page: RolePage }) {
  const { role, questions } = page
  const session = role.sessions[0]
  const { turns, why } = useTalk(session?.sid)
  const box = useRef<HTMLDivElement>(null)
  const isAtEnd = useRef(true)
  const [isLate, setIsLate] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setIsLate(true), SILENT_MS)
    return () => clearTimeout(timer)
  }, [])
  const shown = `${turns?.length}-${turns?.at(-1)?.text.length}-${questions.length}`
  // La suite se montre seule, sauf si la personne est remontée lire.
  useEffect(() => {
    if (isAtEnd.current && box.current) box.current.scrollTop = box.current.scrollHeight
  }, [shown])
  return (
    <>
      <div ref={box} className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4 lg:px-6"
        onScroll={({ currentTarget: it }) => { isAtEnd.current = it.scrollHeight - it.scrollTop - it.clientHeight < NEAR_PX }}>
        {!session && <p className="text-mute">{role.startup ? "Sa session n'a pas fini de démarrer" : 'Aucune session ouverte'} : sa conversation se lira ici ensuite.</p>}
        {session && !turns && (
          <p className="max-w-2xl text-mute">
            {missing(why, isLate, session.machine, page.project)}
            {(why !== 'wait' || isLate) && session.hasScreen && <>{' '}<Link to={`/ecran/${session.sid}`} className="font-semibold whitespace-nowrap text-ink">Voir l'écran en direct ›</Link></>}
          </p>
        )}
        {turns?.length === 0 && <p className="text-mute">Aucun échange pour l'instant.</p>}
        {turns && <Talk turns={turns} />}
        {session?.state === 'waiting' && (
          <p className="max-w-2xl rounded-2xl border border-wait-dot px-3.5 py-2">
            Une question attend une réponse à l'écran de la session.{' '}
            {session.hasScreen && <Link to={`/ecran/${session.sid}`} className="font-semibold whitespace-nowrap">Voir l'écran ›</Link>}
          </p>
        )}
        {questions.map(one => <QuestionCard key={one.id} question={one} />)}
      </div>
      <div className="border-t border-hair"><WriteTo role={role} /></div>
    </>
  )
}

export function ConversationPage() {
  const { data: page, error } = useRole(useParams().role!)
  if (!page) return <Shell><Pending error={error} /></Shell>
  return (
    <Shell isConversation>
      <title>{`Conversation de ${page.role.name} · yah`}</title>
      <AgentPanes current={page.role.name}>
        <RoleHead page={page} tab="talk" />
        <Conversation key={page.role.name} page={page} />
      </AgentPanes>
    </Shell>
  )
}
