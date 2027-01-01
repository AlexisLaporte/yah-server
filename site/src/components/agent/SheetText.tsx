import { useState } from 'react'
import { type Agent, useAgentAct, useModels, useOldCard } from '@/api/agents'
import { Refusal } from '@/api/client'
import { FIELD } from '@/components/Panes'
import { Prose } from '@/components/Prose'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { dayText } from '@/lib/todos'
import { dayOf } from '@/lib/time'

const said = (one: { by: string; at: number }) => `${one.by}, ${dayText(dayOf(new Date(one.at)), dayOf(new Date()))}`

/** La fiche d'un agent : la lire, l'écrire sur place, partir d'un modèle, relire une ancienne version. Changée entre-temps, elle ne s'écrase pas sans être lue. */
export function SheetText({ agent }: { agent: Agent }) {
  const act = useAgentAct(agent.name), version = agent.card?.version ?? 0, canWrite = agent.can.includes('write')
  const [draft, setDraft] = useState<{ text: string; version: number } | null>(null), [old, setOld] = useState<number | null>(null)
  const models = useModels(draft !== null && !agent.card), before = useOldCard(agent.name, old), hasMoved = draft !== null && draft.version !== version
  return (
    <section aria-label="Fiche" className="flex flex-col gap-3">
      <div className="flex min-h-11 items-center justify-between gap-3 border-b border-line">
        <h2 className="text-sm font-bold">Fiche</h2>
        {!draft && canWrite && <Button variant="ghost" onClick={() => setDraft({ text: agent.card?.text ?? '', version })}>{agent.card ? 'Modifier' : 'Écrire'}</Button>}
      </div>
      {draft ? (
        <form className="flex flex-col gap-2.5" onSubmit={event => { event.preventDefault(); act.mutate({ to: 'card', text: draft.text, version: draft.version }, { onSuccess: () => setDraft(null) }) }}>
          {!agent.card && models.data && models.data.length > 0 && (
            <select aria-label="Partir d'un modèle" value="" onChange={event => { const found = models.data.find(one => one.name === event.target.value); if (found) setDraft({ ...draft, text: found.body }) }} className={FIELD}>
              <option value="">Partir d'un modèle…</option>{models.data.map(one => <option key={one.name} value={one.name}>{one.name} : {one.line}</option>)}
            </select>
          )}
          <textarea autoFocus value={draft.text} onChange={event => setDraft({ ...draft, text: event.target.value })} aria-label="Texte de la fiche" rows={14} className="field-sizing-content max-h-[60dvh] min-h-60 w-full resize-none rounded-xl border border-edge bg-desk px-3.5 py-3 text-base leading-relaxed" />
          {hasMoved && (
            <div role="status" className="flex flex-col gap-2 rounded-xl bg-card p-3.5 text-sm">
              <p><b>La fiche a changé pendant que tu écrivais.</b> Voici ce qu'elle est devenue ; ton texte est gardé au-dessus.</p>
              <p className="max-h-60 overflow-y-auto wrap-anywhere whitespace-pre-wrap text-mute">{agent.card?.text}</p>
              <Button className="self-start whitespace-normal" onClick={() => { act.reset(); setDraft({ ...draft, version }) }}>J'ai lu, garder le mien</Button>
            </div>
          )}
          {!(act.error instanceof Refusal && act.error.status === 412) && <Refused error={act.error} />}
          <div className="flex gap-2"><Button type="submit" variant="primary" disabled={act.isPending || hasMoved || !draft.text.trim()}>Enregistrer</Button><Button variant="ghost" onClick={() => { act.reset(); setDraft(null) }}>Annuler</Button></div>
        </form>
      ) : agent.card ? <><Prose text={agent.card.text} /><p className="text-[13px] text-mute">Version {agent.card.version}, {said(agent.card)}</p></> : <p className="text-mute">Pas encore écrite.</p>}
      {agent.versions.length > 1 && !draft && (
        <details className="text-sm">
          <summary className="flex min-h-11 cursor-pointer items-center font-semibold">Versions d'avant</summary>
          <div className="flex flex-wrap gap-1.5">{agent.versions.slice(1).map(one => <Button key={one.version} aria-pressed={old === one.version} onClick={() => setOld(old === one.version ? null : one.version)}>{one.version}, {said(one)}</Button>)}</div>
          {old !== null && before.data && <div className="mt-3 rounded-xl bg-card p-3.5"><Prose text={before.data.text} /></div>}
        </details>
      )}
    </section>
  )
}
