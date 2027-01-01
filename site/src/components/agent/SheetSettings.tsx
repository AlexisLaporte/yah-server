import { type ReactNode, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { type Agent, type Choices, useAgentAct, useChoices, usePlaceUnder } from '@/api/agents'
import { useTeam } from '@/api/queries'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Readers } from './Readers'
import { Button } from '@/components/ui/button'
import { everyRole } from '@/lib/roles'

const groupLabel = (name: string) => (name === '_' ? 'Transverses' : name)

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section aria-label={title} className="flex flex-col gap-2.5"><h2 className="border-b border-line pb-1.5 text-sm font-bold">{title}</h2>{children}</section>
)
const Field = ({ label, children }: { label: string; children: ReactNode }) => <label className="flex min-w-0 flex-col gap-1 text-[13px] font-semibold">{label}{children}</label>

/** Son groupe, son équipe, où il intervient aussi ; archivé, le même geste le rouvre là. */
function Place({ agent, choices }: { agent: Agent; choices: Choices }) {
  const act = useAgentAct(agent.name), [group, setGroup] = useState(agent.group), [team, setTeam] = useState(agent.team ?? ''), [helps, setHelps] = useState(agent.helps ?? '')
  const teams = choices.teams.filter(one => one.group === group), isSame = group === agent.group && team === (agent.team ?? '') && helps === (agent.helps ?? '')
  return (
    <Section title="Sa place">
      <form className="flex flex-col gap-3" onSubmit={event => { event.preventDefault(); act.mutate({ to: 'place', group, team: team || null, helps: helps || null, version: agent.version }) }}>
        <Field label="Groupe"><select value={group} onChange={event => { setGroup(event.target.value); setTeam('') }} className={`${FIELD} font-normal`}>{choices.groups.map(one => <option key={one} value={one}>{groupLabel(one)}</option>)}</select></Field>
        <Field label="Équipe"><select value={team} onChange={event => setTeam(event.target.value)} className={`${FIELD} font-normal`}><option value="">Aucune</option>{teams.map(one => <option key={one.name} value={one.name}>{one.name}, chef {one.lead}</option>)}</select></Field>
        <Field label="Intervient aussi dans"><select value={helps} onChange={event => setHelps(event.target.value)} className={`${FIELD} font-normal`}><option value="">Nulle part ailleurs</option>{choices.teams.filter(one => one.name !== team).map(one => <option key={one.name} value={one.name}>{one.name} ({groupLabel(one.group)})</option>)}</select></Field>
        {!agent.isPrivate && (group !== agent.group || !agent.isActive) && <Readers group={group} />}
        <Button type="submit" variant="primary" className="self-start" disabled={act.isPending || (isSame && agent.isActive)}>{agent.isActive ? 'Enregistrer sa place' : 'Rouvrir là'}</Button>
        <Refused error={act.error} />
      </form>
    </Section>
  )
}

/** Un agent déjà là, à mettre sous lui. Les actifs seuls : le geste rouvrirait un agent archivé. */
function Bring({ agent, others }: { agent: Agent; others: string[] }) {
  const act = usePlaceUnder(agent.name), [name, setName] = useState('')
  if (!others.length) return null
  return (
    <form className="flex flex-col gap-2" onSubmit={event => { event.preventDefault(); act.mutate(name, { onSuccess: () => setName('') }) }}>
      <Field label="Placer un agent sous lui"><select value={name} onChange={event => setName(event.target.value)} className={`${FIELD} font-normal`}><option value="">Choisir…</option>{others.map(one => <option key={one} value={one}>{one}</option>)}</select></Field>
      <Button type="submit" className="self-start" disabled={act.isPending || !name}>Placer sous lui</Button>
      <Refused error={act.error} />
    </form>
  )
}

/** L'équipe qu'il dirige : son nom, son chef ; et un agent de plus sous lui. */
function Crew({ agent }: { agent: Agent }) {
  const act = useAgentAct(agent.name), navigate = useNavigate(), team = useTeam().data
  const [name, setName] = useState(agent.leads ?? ''), [lead, setLead] = useState(agent.name)
  const all = team ? everyRole(team) : [], under = all.filter(one => one.manager === agent.name)
  // Ni lui, ni ceux déjà sous lui, ni son propre chef : le serveur refuse toute autre boucle.
  const others = all.filter(one => one.name !== agent.name && one.name !== agent.manager && one.manager !== agent.name).map(one => one.name)
  return (
    <Section title={agent.leads ? `Son équipe : ${agent.leads}` : 'Son équipe'}>
      <p className={under.length ? '' : 'text-mute'}>{under.length ? under.map((one, index) => <span key={one.name}>{index > 0 && ' · '}<Link to={`/equipe/${encodeURIComponent(one.name)}/fiche`} className="font-semibold hover:underline">{one.name}</Link></span>) : 'Aucun agent sous lui.'}</p>
      {agent.can.includes('team') && (
        <details><summary className="flex min-h-11 cursor-pointer items-center text-sm font-semibold">Renommer l'équipe, ou lui donner un autre chef</summary>
          <form className="flex flex-col gap-3" onSubmit={event => { event.preventDefault(); act.mutate({ to: 'team', name: name.trim(), lead }, { onSuccess: () => lead !== agent.name && navigate(`/equipe/${encodeURIComponent(lead)}/fiche`) }) }}>
            <Field label="Nom de l'équipe"><input required maxLength={80} value={name} onChange={event => setName(event.target.value)} className={`${FIELD} font-normal`} /></Field>
            <Field label="Chef"><select value={lead} onChange={event => setLead(event.target.value)} className={`${FIELD} font-normal`}>{[agent.name, ...under.map(one => one.name)].map(one => <option key={one} value={one}>{one}</option>)}</select></Field>
            {lead !== agent.name && <p className="text-[13px]">Tous les agents de l'équipe passent sous {lead}, « {agent.name} » compris.</p>}
            <Button type="submit" variant="primary" className="self-start" disabled={act.isPending || !name.trim()}>Enregistrer</Button>
            <Refused error={act.error} />
          </form>
        </details>
      )}
      <Bring agent={agent} others={others} />
      {agent.group !== '_' && <Button asChild className="self-start"><Link to={`/groupe/${encodeURIComponent(agent.group)}/agent?sous=${encodeURIComponent(agent.name)}`}>Créer un agent sous lui</Link></Button>}
    </Section>
  )
}

function Names({ agent }: { agent: Agent }) {
  const act = useAgentAct(agent.name), title = useAgentAct(agent.name), navigate = useNavigate()
  const [name, setName] = useState(agent.name), [long, setLong] = useState(agent.longName ?? '')
  return (
    <Section title="Nom">
      {agent.can.includes('name') && (
        <form className="flex flex-col gap-2" onSubmit={event => { event.preventDefault(); act.mutate({ to: 'name', name: name.trim(), version: agent.version }, { onSuccess: after => navigate(`/equipe/${encodeURIComponent(after.name)}/fiche`, { replace: true }) }) }}>
          <Field label="Son nom"><input required maxLength={80} value={name} onChange={event => setName(event.target.value)} spellCheck={false} autoCapitalize="none" className={`${FIELD} font-normal`} /></Field>
          <p className="text-[13px] text-mute">Ses tâches, ses messages, sa fiche et sa session le suivent.</p>
          <Button type="submit" className="self-start" disabled={act.isPending || !name.trim() || name.trim() === agent.name}>Renommer</Button>
          <Refused error={act.error} />
        </form>
      )}
      {agent.can.includes('longName') && (
        <form className="flex flex-col gap-2" onSubmit={event => { event.preventDefault(); title.mutate({ to: 'long-name', longName: long.trim() }) }}>
          <Field label="Nom long"><input value={long} onChange={event => setLong(event.target.value)} maxLength={80} className={`${FIELD} font-normal`} /></Field>
          <p className="text-[13px] text-mute">Affiché avec son nom. On lui écrit toujours par « {agent.name} ».</p>
          <Button type="submit" className="self-start" disabled={title.isPending || long.trim() === (agent.longName ?? '')}>Enregistrer</Button>
          <Refused error={title.error} />
        </form>
      )}
      {agent.formerNames.length > 0 && <p className="text-[13px] text-mute">Anciens noms, qui mènent toujours ici : {agent.formerNames.join(', ')}.</p>}
      {agent.citing.length > 0 && <p className="text-[13px] text-mute">Ces textes citent encore un ancien nom, à corriger : {agent.citing.map(one => (one.kind === 'role' ? `fiche de ${one.name}` : `${one.kind === 'brief' ? 'but et règles' : '« En ce moment »'} de ${one.group}`)).join(' ; ')}.</p>}
    </Section>
  )
}

/** Caché ou non aux autres personnes de son groupe ; archivé. */
function Ends({ agent }: { agent: Agent }) {
  const act = useAgentAct(agent.name), [isAsked, setIsAsked] = useState(false)
  const canHide = agent.can.includes('private'), isMuted = !agent.can.includes('archive')
  return (
    <>
      {canHide && (
        <Section title="Qui le voit">
          <p className="text-sm">{agent.isPrivate ? "Caché : les autres personnes du groupe ne voient ni lui, ni ses tâches." : 'Les autres personnes de son groupe le voient, et ses tâches.'}</p>
          {agent.isPrivate && <p className="text-sm"><b>Montré, les autres personnes du groupe liront ce qu'il écrit à partir de maintenant, pas ce qui précède.</b></p>}
          <p className="text-[13px] text-mute">Caché, les textes du groupe peuvent encore citer son nom.</p>
          <Button className="self-start" disabled={act.isPending} onClick={() => act.mutate({ to: 'private', isPrivate: !agent.isPrivate })}>{agent.isPrivate ? 'Le montrer' : 'Le cacher'}</Button>
        </Section>
      )}
      {agent.isActive && (
        <Section title="Archiver">
          {isMuted ? <p className="text-sm text-mute">{agent.archiveBlocked}</p> : isAsked ? (
            <div className="flex flex-col gap-2"><p className="text-sm">Il ne prendra plus de tâche. Tu pourras le rouvrir ; sa fiche est gardée.</p>
              <div className="flex flex-wrap gap-2"><Button className="text-fail" disabled={act.isPending} onClick={() => act.mutate({ to: 'archive', version: agent.version })}>Archiver « {agent.name} »</Button><Button variant="ghost" onClick={() => setIsAsked(false)}>Annuler</Button></div></div>
          ) : <Button className="self-start" onClick={() => setIsAsked(true)}>Archiver…</Button>}
        </Section>
      )}
      <Refused error={act.error} />
    </>
  )
}

export function SheetSettings({ agent }: { agent: Agent }) {
  const choices = useChoices().data, key = `${agent.name}:${agent.version}`
  return (
    <>
      {choices && (agent.can.includes('place') || agent.can.includes('reopen')) && <Place key={`place:${key}`} agent={agent} choices={choices} />}
      {agent.isActive && <Crew key={`crew:${key}:${agent.leads}`} agent={agent} />}
      {agent.isActive && <Names key={`names:${key}:${agent.longName}`} agent={agent} />}
      <Ends agent={agent} />
    </>
  )
}
