import { useTeam } from '@/api/queries'
import { RoleList } from '@/components/RoleList'
import { Pending, Shell } from '@/components/Shell'
import { Around, Awaiting } from './Overview'

/** L'accueil : ce qui attend la personne, les équipes et leur organigramme, puis le reste. */
export function TeamPage() {
  const { data: team, error } = useTeam()
  if (!team) return <Shell><Pending error={error} /></Shell>
  return (
    <Shell>
      <title>Équipe · yah</title>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-[86rem] flex-col gap-6 px-4 pt-4 pb-8 lg:px-8 lg:pt-6">
          <h1 className="text-[26px] font-bold tracking-tight">Équipe</h1>
          <Awaiting team={team} />
          <RoleList team={team} />
          <div className="flex max-w-3xl flex-col gap-7 pt-4"><Around team={team} /></div>
        </div>
      </div>
    </Shell>
  )
}
