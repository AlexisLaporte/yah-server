import { useState } from 'react'
import { type Group, useGroupAct } from '@/api/groups'
import { Refusal } from '@/api/client'
import { Prose } from '@/components/Prose'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'

type Kind = 'brief' | 'current'
const HINTS: Record<Kind, string> = { brief: 'Donné à tous les agents du groupe.', current: 'Le cap et les priorités. Donné aux chefs du groupe.' }

/** Un texte du groupe, à lire puis à écrire sur place. S'il a changé entre-temps, les deux versions se montrent, et rien ne s'écrase sans un second geste. */
function Text({ group, kind, title }: { group: Group; kind: Kind; title: string }) {
  const act = useGroupAct(group.name), held = group[kind], version = held?.version ?? 0
  const [draft, setDraft] = useState<{ text: string; version: number } | null>(null), hasMoved = draft !== null && draft.version !== version
  const save = () => draft && act.mutate({ to: `text/${kind}`, text: draft.text, version: draft.version }, { onSuccess: () => setDraft(null) })
  return (
    <section aria-label={title} className="flex flex-col gap-3">
      <div className="flex min-h-11 items-center justify-between gap-3 border-b border-line">
        <h2 className="text-sm font-bold">{title}</h2>
        {!draft && group.can.includes('write') && <Button variant="ghost" aria-label={`Modifier « ${title} »`} onClick={() => setDraft({ text: held?.text ?? '', version })}>{held ? 'Modifier' : 'Écrire'}</Button>}
      </div>
      {draft ? (
        <form className="flex flex-col gap-2.5" onSubmit={event => { event.preventDefault(); save() }}>
          <p className="text-[13px] text-mute">{HINTS[kind]}{group.people.length > 0 && <b className="text-ink"> Lu aussi par {group.people.map(one => one.name).join(', ')}.</b>}</p>
          <textarea autoFocus value={draft.text} onChange={event => setDraft({ ...draft, text: event.target.value })} aria-label={title} rows={10} className="field-sizing-content max-h-[60dvh] min-h-48 w-full resize-none rounded-xl border border-edge bg-desk px-3.5 py-3 text-base leading-relaxed" />
          {hasMoved && (
            <div role="status" className="flex flex-col gap-2 rounded-xl bg-card p-3.5 text-sm">
              <p><b>Ce texte a changé pendant que tu écrivais.</b> Voici ce qu'il est devenu ; le tien est gardé au-dessus.</p>
              <p className="max-h-60 overflow-y-auto wrap-anywhere whitespace-pre-wrap text-mute">{held?.text ?? 'Vide.'}</p>
              <Button className="self-start whitespace-normal" onClick={() => { act.reset(); setDraft({ ...draft, version }) }}>J'ai lu, garder le mien</Button>
            </div>
          )}
          {!(act.error instanceof Refusal && act.error.status === 412) && <Refused error={act.error} />}
          <div className="flex gap-2"><Button type="submit" variant="primary" disabled={act.isPending || hasMoved || !draft.text.trim()}>Enregistrer</Button><Button variant="ghost" onClick={() => { act.reset(); setDraft(null) }}>Annuler</Button></div>
        </form>
      ) : held ? <Prose text={held.text} /> : <p className="text-mute">Rien n'est encore écrit.</p>}
    </section>
  )
}

export const Texts = ({ group }: { group: Group }) => <><Text group={group} kind="brief" title="But et règles" /><Text group={group} kind="current" title="En ce moment" /></>
