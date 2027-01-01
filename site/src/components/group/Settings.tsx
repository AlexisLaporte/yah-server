import { useState } from 'react'
import { type Group, useGroupAct } from '@/api/groups'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { tint } from '@/lib/tint'

const many = (count: number, one: string) => `${count} ${one}${count > 1 ? 's' : ''}`
const H = 'border-b border-line pb-1.5 text-sm font-bold'

export function Settings({ group }: { group: Group }) {
  const act = useGroupAct(group.name), [folder, setFolder] = useState(group.folder ?? ''), [asked, setAsked] = useState<string | null>(null)
  const can = new Set(group.can), { archive } = group
  return (
    <>
      {can.has('color') && (
        <section className="flex flex-col gap-3"><h2 className={H}>Couleur du nom</h2>
          <div role="group" aria-label="Couleur du nom" className="flex flex-wrap gap-2">
            {[null, ...group.colors].map(one => <button key={one ?? ''} type="button" aria-pressed={one === group.color} disabled={act.isPending} style={tint(one)} onClick={() => act.mutate({ to: 'color', color: one })} className="min-h-11 rounded-full border border-line px-4 text-sm font-semibold first-letter:uppercase aria-pressed:border-2 aria-pressed:border-current">{one ?? 'aucune'}</button>)}
          </div>
        </section>
      )}
      {can.has('folder') && (
        <section className="flex flex-col gap-2"><h2 className={H}>Dossier de travail</h2>
          <p className="text-[13px] text-mute">Où ses agents travaillent sur chaque machine, sous le dossier des projets.</p>
          <form className="flex flex-wrap gap-2" onSubmit={event => { event.preventDefault(); act.mutate({ to: 'folder', folder: folder.trim() || null, version: group.version }) }}>
            <input value={folder} onChange={event => setFolder(event.target.value)} aria-label="Dossier de travail" placeholder="Aucun" autoCapitalize="none" spellCheck={false} className={`${FIELD} flex-1 basis-52`} />
            <Button type="submit" disabled={act.isPending || folder.trim() === (group.folder ?? '')}>Enregistrer</Button>
          </form>
        </section>
      )}
      {(archive || group.archiveBlocked) && (
        <section className="flex flex-col gap-2.5"><h2 className={H}>Archiver le groupe</h2>
          {group.archiveBlocked ? <p className="text-sm text-mute">Pas maintenant : {group.archiveBlocked}</p> : asked === null
            ? <Button className="self-start" onClick={() => setAsked(archive!.stamp)}>Archiver…</Button> : (
              <div className="flex flex-col gap-3 rounded-2xl border border-line p-3.5 text-sm">
                <p>{archive!.roles.length ? <>Ses {many(archive!.roles.length, 'agent')} seront archivés avec lui : {archive!.roles.join(', ')}. </> : 'Il n\'a aucun agent. '}{archive!.tasks > 0 && <b>{many(archive!.tasks, 'tâche')} en cours {archive!.tasks > 1 ? 'seront abandonnées' : 'sera abandonnée'}. </b>}Tu pourras le rouvrir ; ses textes sont gardés.</p>
                {asked !== archive!.stamp && <p role="status" className="font-semibold">Ce groupe vient de changer : relis ce qui précède.</p>}
                <div className="flex flex-wrap gap-2">{asked === archive!.stamp ? <Button className="text-fail" disabled={act.isPending} onClick={() => act.mutate({ to: 'archive', stamp: asked })}>Archiver « {group.name} »</Button> : <Button onClick={() => setAsked(archive!.stamp)}>J'ai relu</Button>}<Button variant="ghost" onClick={() => setAsked(null)}>Annuler</Button></div>
              </div>
            )}
        </section>
      )}
      <Refused error={act.error} />
    </>
  )
}

/** Un groupe archivé : le rouvrir, avec ceux de ses agents qu'elle choisit. Ceux partis du même geste sont cochés. */
export function Reopen({ group }: { group: Group }) {
  const act = useGroupAct(group.name), [roles, setRoles] = useState(() => group.archivedRoles.filter(one => one.isTogether).map(one => one.name))
  return (
    <form className="flex flex-col gap-4" onSubmit={event => { event.preventDefault(); act.mutate({ to: 'reopen', roles, version: group.version }) }}>
      <p>Ce groupe est archivé.</p>
      {group.archivedRoles.length > 0 && <fieldset><legend className="text-[13px] font-semibold">Les agents à rouvrir avec lui</legend>{group.archivedRoles.map(one => <label key={one.name} className="flex min-h-11 items-center gap-3 border-b border-hair"><input type="checkbox" className="size-5 accent-primary" checked={roles.includes(one.name)} onChange={({ target }) => setRoles(now => (target.checked ? [...now, one.name] : now.filter(it => it !== one.name)))} />{one.name}</label>)}</fieldset>}
      <Button type="submit" variant="primary" className="self-start" disabled={act.isPending}>Rouvrir</Button>
      <Refused error={act.error} />
    </form>
  )
}
