import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useNewGroup } from '@/api/groups'
import { FIELD } from '@/components/Panes'
import { Refused } from '@/components/Refused'
import { Button } from '@/components/ui/button'

export function NewGroup() {
  const add = useNewGroup(), navigate = useNavigate(), [name, setName] = useState(''), [folder, setFolder] = useState('')
  return (
    <form className="flex max-w-xl flex-col gap-4 overflow-y-auto px-4 py-3 lg:px-7 lg:py-5"
      onSubmit={event => { event.preventDefault(); add.mutate({ name: name.trim(), ...(folder.trim() && { folder: folder.trim() }) }, { onSuccess: made => navigate(`/groupe/${encodeURIComponent(made.name)}?voir=but`, { replace: true }) }) }}>
      <Link to="/groupe" className="-ml-1 flex min-h-11 w-fit items-center pr-3 text-sm font-semibold text-mute lg:hidden">‹ Groupes</Link>
      <h1 className="text-xl font-bold tracking-tight lg:text-2xl">Nouveau groupe</h1>
      <label className="flex flex-col gap-1 text-[13px] font-semibold">Son nom<input required autoFocus value={name} onChange={event => setName(event.target.value)} autoCapitalize="none" className={`${FIELD} font-normal`} /></label>
      <label className="flex flex-col gap-1 text-[13px] font-semibold">Dossier de travail, si besoin<input value={folder} onChange={event => setFolder(event.target.value)} autoCapitalize="none" spellCheck={false} className={`${FIELD} font-normal`} /></label>
      <Button type="submit" variant="primary" className="self-start" disabled={add.isPending || !name.trim()}>Créer</Button>
      <Refused error={add.error} />
    </form>
  )
}
