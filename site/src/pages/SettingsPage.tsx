import { useState } from 'react'
import { type Rules, type Settings, useSettings, useSettingsAct } from '@/api/account'
import { Devices } from '@/components/Devices'
import { Notifications } from '@/components/Notifications'
import { hasEnd } from '@/lib/place'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Pending, Shell } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { dayText } from '@/lib/todos'
import { dayOf } from '@/lib/time'

const COLOURS: Record<string, string> = { high: 'rouge', medium: 'orange', low: 'aucune' }
// Les bornes sont celles de yah/preferences.py ; au-delà, le serveur refuse.
type Field = [keyof Rules, string, string?, [number, number]?]
const SECTIONS: [string, string, Field[]][] = [
  ['Dates des tâches', '', [['noticeDays', 'Sans rappel, une tâche revient et se colore avant son échéance', 'jours avant', [0, 60]], ['morning', 'Heure à laquelle les rappels arrivent', 'h', [0, 23]]]],
  ["Couleur d'une tâche à faire maintenant", "Avant son rappel, une tâche n'a pas de couleur.", [['p1Reached', 'Urgente (P1), dont la date est arrivée'], ['p1Undated', 'Urgente (P1), sans date'], ['p2Reached', 'P2 dont la date est arrivée'], ['p2Undated', 'P2 sans date']]],
  ['Toujours en rouge', 'Quelle que soit la priorité, même avant le rappel.', [['redDue', 'Échéance du jour ou dépassée'], ['redStarred', 'Tâche à étoile'], ['redBlocking', "Tâche qui bloque quelqu'un"]]],
  ['Sessions', '', [['restMinutes', 'Une session est dite « au repos depuis » après', 'minutes', [1, 1440]], ['infoWakes', 'Une info entre sessions réveille la session qui la reçoit'],
    ['nudges', 'Relancer, une fois par jour, une session au repos depuis 15 minutes avec du travail à faire'], ['screenMinutes', "L'écran en direct s'arrête seul après", 'minutes', [1, 60]]]],
]
const LABELS = new Map(SECTIONS.flatMap(([, , fields]) => fields.map(([name, label]) => [name as string, label])))
const said = (value: unknown) => (typeof value === 'boolean' ? (value ? 'oui' : 'non') : COLOURS[String(value)] ?? String(value))

function Form({ found }: { found: Settings }) {
  const act = useSettingsAct(), [draft, setDraft] = useState<Partial<Rules>>({})
  // Ce qu'elle n'a pas touché suit ce qui est en vigueur.
  const rules = { ...found.rules, ...draft }, isSame = (Object.keys(draft) as (keyof Rules)[]).every(name => draft[name] === found.rules[name])
  const set = (name: keyof Rules, value: unknown) => setDraft(now => ({ ...now, [name]: value }))
  return (
    <form className="flex min-w-0 flex-col gap-7" onSubmit={event => { event.preventDefault(); act.mutate({ rules, version: found.version }, { onSuccess: () => setDraft({}) }) }}>
      {SECTIONS.map(([title, hint, fields]) => (
        <section key={title} aria-label={title}>
          <h2 className="border-b border-line pb-1.5 text-sm font-bold">{title}</h2>
          {hint && <p className="pt-2 text-[13px] text-mute">{hint}</p>}
          {fields.map(([name, label, unit, bounds]) => (
            <label key={name} className="flex min-h-13 items-center justify-between gap-4 border-b border-hair py-1.5">
              <span>{label}</span>
              <span className="flex shrink-0 items-center gap-2 text-[13px] text-mute">
                {typeof rules[name] === 'boolean' ? <input type="checkbox" checked={rules[name]} onChange={event => set(name, event.target.checked)} className="size-5 accent-primary" />
                  : bounds ? <input type="number" required min={bounds[0]} max={bounds[1]} value={String(rules[name])} onChange={event => set(name, event.target.value === '' ? '' : Number(event.target.value))} className={`${FIELD} w-21 text-ink`} />
                    : <select value={String(rules[name])} onChange={event => set(name, event.target.value)} className={`${FIELD} text-ink`}>{Object.entries(COLOURS).map(([key, one]) => <option key={key} value={key}>{one}</option>)}</select>}
                {unit}
              </span>
            </label>
          ))}
        </section>
      ))}
      <Button type="submit" variant="primary" className="self-start" disabled={act.isPending || isSame}>Enregistrer</Button>
      <Refused error={act.error} />
    </form>
  )
}

export function SettingsPage() {
  const { data: found, error } = useSettings(), pause = useSettingsAct(), today = dayOf(new Date()), on = (at: number) => dayText(dayOf(new Date(at)), today)
  if (!found) return <Shell><Pending error={error} /></Shell>
  return (
    <Shell current={null}>
      <title>Réglages · yah</title>
      <div className="flex-1 overflow-y-auto px-4 py-4 lg:px-8">
        <div className="grid max-w-5xl gap-x-12 gap-y-7 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="flex min-w-0 flex-col gap-7">
            <div><h1 className="text-xl font-bold tracking-tight lg:text-2xl">Réglages</h1><p className="text-mute">Sauf les notifications, ils valent pour toutes tes machines.</p></div>
            <section aria-label="Pause" className="flex flex-col gap-2">
              <b>{found.paused ? <span className="text-fail">Tes agents sont en pause</span> : 'Mettre tes agents en pause'}</b>
              <p className="text-sm text-mute">{found.paused ? `Depuis ${on(found.paused.since)} (${found.paused.by}) : ` : 'En pause, '}aucun message ne devient un tour, et aucune notification ne part.</p>
              <Button variant={found.paused ? 'primary' : 'outline'} className="self-start" disabled={pause.isPending} onClick={() => pause.mutate({ on: !found.paused })}>{found.paused ? 'Reprendre' : 'Mettre en pause'}</Button>
              <Refused error={pause.error} />
            </section>
            {hasEnd() ? <Devices pushKey={found.pushKey} devices={found.devices} /> : <Notifications pushKey={found.pushKey} />}
            <Form found={found} />
          </div>
          <aside className="flex min-w-0 flex-col gap-2 text-sm">
            <h2 className="border-b border-line pb-1.5 font-bold">Derniers changements</h2>
            {!found.history.length && <p className="text-mute">Aucun : ce sont les valeurs de départ.</p>}
            {found.history.map(one => <p key={one.version} className="border-b border-hair pb-2">{one.changes.map(it => <span key={it.rule} className="block">{LABELS.get(it.rule) ?? it.rule} : {said(it.before)} → <b>{said(it.after)}</b></span>)}<span className="text-mute">{one.by}, {on(one.at)}</span></p>)}
            <h2 className="border-b border-line pt-4 pb-1.5 font-bold">Sur chaque machine</h2>
            <p className="text-mute">Les groupes dont l'écran et les conversations se montrent ici se règlent sur la machine elle-même, dans <code>~/.config/yah/local.json</code>, jamais depuis ce site.</p>
          </aside>
        </div>
      </div>
    </Shell>
  )
}
