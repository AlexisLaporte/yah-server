import type { Terminal } from '@xterm/xterm'
import '@xterm/xterm/css/xterm.css'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { usePreferences, useTeam } from '@/api/queries'
import { type Frame, useDirect, type Why } from '@/api/direct'
import { Pending } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { Back } from '@/components/ui/icons'
import { cn } from '@/lib/cn'
import { drawn, terminalOf } from '@/lib/frame'
import { everyRole, roleLink } from '@/lib/roles'

const LARGEST_PX = 15, SMALLEST_PX = 9
// La largeur d'un caractère et la hauteur d'une ligne, pour une taille de 1.
const RATIO = 0.602, LINE = 1.2

const said = (why: Why, machine: string): string => ({
  wait: "J'attends l'écran, quelques secondes…",
  offline: `${machine} ne répond pas : l'écran en direct n'y tourne pas, ou il est coupé.`,
  terminal: "Le terminal de cette session ne se montre pas en direct.",
  setting: `${machine} ne permet pas de montrer l'écran de cette session.`,
  closed: "Cette session s'est fermée.",
  mask: "Les secrets de cet écran n'ont pas pu être masqués : il n'est pas montré.",
  sign: "La session n'a pas pu montrer que son écran est regardé : il n'est pas envoyé.",
  lost: "L'écran s'est arrêté : la session s'est fermée, ou ta connexion a expiré.",
})[why]

/** Le terminal : il affiche, et ne prend ni frappe ni collage. */
function Live({ sid, machine, minutes }: { sid: string; machine: string; minutes: number }) {
  const frame = useRef<HTMLDivElement>(null), box = useRef<HTMLDivElement>(null)
  const terminal = useRef<Terminal | null>(null)
  const [isOn, setIsOn] = useState(true)
  useEffect(() => {
    if (!isOn) return
    const timer = setTimeout(() => setIsOn(false), minutes * 60_000)
    return () => clearTimeout(timer)
  }, [isOn, minutes])
  useEffect(() => {
    const it = terminalOf({
      disableStdin: true, cursorBlink: false, cursorInactiveStyle: 'block', fontSize: SMALLEST_PX,
      fontFamily: 'ui-monospace, "JetBrains Mono", Menlo, Consolas, monospace', theme: { background: '#080707', foreground: '#e3e3e3' },
      // Un lien venu du terminal ne s'ouvre pas.
      linkHandler: { activate: () => {} },
    })
    it.open(box.current!)
    terminal.current = it
    // Aussi grand que la page le permet ; trop petit pour se lire, il défile.
    const fit = () => {
      const { clientWidth, clientHeight } = frame.current!
      const fitting = Math.floor(Math.min(clientWidth / it.cols / RATIO, clientHeight / it.rows / LINE))
      it.options.fontSize = Math.min(LARGEST_PX, Math.max(SMALLEST_PX, fitting))
    }
    const resized = it.onResize(fit)
    const seen = new ResizeObserver(fit)
    seen.observe(frame.current!)
    return () => { terminal.current = null; seen.disconnect(); resized.dispose(); it.dispose() }
  }, [])
  const show = (next: Frame) => {
    if (next.whole) terminal.current?.resize(next.cols, next.rows)
    terminal.current?.write(drawn(next))
  }
  const why = useDirect('screen', isOn ? sid : undefined, show)
  return (
    <>
      {!isOn && <div className="flex items-center gap-3 p-4"><p className="text-mute">Arrêté après {minutes} minute{minutes > 1 && 's'}.</p><Button onClick={() => setIsOn(true)}>Reprendre</Button></div>}
      {isOn && why && <p role="status" className="p-4 text-mute">{said(why, machine)}</p>}
      <div ref={frame} className={cn('min-h-0 flex-1 overflow-auto bg-[#080707]', (!isOn || why !== null) && 'invisible')}><div ref={box} className="w-max" /></div>
    </>
  )
}

export function ScreenPage() {
  const sid = useParams().sid!
  const { data: team, error } = useTeam()
  const rules = usePreferences()
  if (!team || !rules.data) return <Pending error={error ?? rules.error} />
  const role = everyRole(team).find(one => one.sessions.some(each => each.sid === sid))
  const session = role?.sessions.find(one => one.sid === sid) ?? team.alone.find(one => one.sid === sid)
  const name = role?.name ?? session?.name ?? sid.slice(0, 8)
  return (
    <div className="flex h-dvh flex-col pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <title>{`Écran de ${name} · yah`}</title>
      <header className="flex items-center gap-1 border-b border-hair py-2 pr-3 pl-1">
        <Button asChild variant="ghost" size="icon"><Link to={role ? roleLink(role.name) : '/equipe'} aria-label="Retour"><Back /></Link></Button>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-lg font-bold tracking-tight">{name}</h1>
          <p className="truncate text-[13px] text-mute">Écran en direct{session && ` · ${session.machine}`} · lecture seule</p>
        </div>
        {session?.link && <Button asChild><a href={session.link} target="_blank" rel="noopener">Ouvrir</a></Button>}
      </header>
      {session ? <Live key={sid} sid={sid} machine={session.machine} minutes={rules.data.screenMinutes} /> : <p className="p-4 text-mute">Cette session n'est pas ouverte.</p>}
    </div>
  )
}
