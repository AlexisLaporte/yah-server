import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { useChoices, useNewAgent } from '@/api/agents'
import { Readers } from '@/components/agent/Readers'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'
import { Shell } from '@/components/Shell'

/** Ajouter un agent à un groupe ; `?sous=` : sous qui le placer. */
export function NewAgentPage() {
  const group = useParams().group!, under = useSearchParams()[0].get('sous') ?? '', navigate = useNavigate()
  const add = useNewAgent(), choices = useChoices().data, [name, setName] = useState(''), [team, setTeam] = useState<string | null>(null)
  const teams = choices?.teams.filter(one => one.group === group) ?? [], chosen = team ?? teams[0]?.name ?? ''
  return (
    <Shell>
      <title>Ajouter un agent · yah</title>
      <form className="flex w-full max-w-xl flex-col gap-4 overflow-y-auto px-4 py-4 lg:px-8"
        onSubmit={event => { event.preventDefault(); add.mutate({ name: name.trim(), group, ...(under ? { under } : chosen && { team: chosen }) }, { onSuccess: made => navigate(`/equipe/${encodeURIComponent(made.name)}/fiche`, { replace: true }) }) }}>
        <Link to={`/groupe/${encodeURIComponent(group)}?voir=membres`} className="-ml-1 flex min-h-11 w-fit items-center pr-3 text-sm font-semibold text-mute">‹ {group}</Link>
        <h1 className="text-xl font-bold tracking-tight lg:text-2xl">Ajouter un agent</h1>
        <label className="flex flex-col gap-1 text-[13px] font-semibold">Son nom<input required autoFocus maxLength={80} value={name} onChange={event => setName(event.target.value)} autoCapitalize="none" className={`${FIELD} font-normal`} /></label>
        {under ? <p className="text-sm">Dans l'équipe de {under}.</p> : teams.length > 0 && (
          <label className="flex flex-col gap-1 text-[13px] font-semibold">Équipe<select value={chosen} onChange={event => setTeam(event.target.value)} className={`${FIELD} font-normal`}><option value="">Aucune</option>{teams.map(one => <option key={one.name} value={one.name}>{one.name}, chef {one.lead}</option>)}</select></label>
        )}
        <Readers group={group} />
        <Button type="submit" variant="primary" className="self-start" disabled={add.isPending || !name.trim() || !choices}>Créer l'agent</Button>
        <Refused error={add.error} />
      </form>
    </Shell>
  )
}
