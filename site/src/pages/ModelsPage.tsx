import { useModels } from '@/api/agents'
import { Prose } from '@/components/Prose'
import { Pending, Shell } from '@/components/Shell'

/** Les modèles de fiche, en entier : une inspiration, reliée à aucune fiche. */
export function ModelsPage() {
  const { data, error } = useModels(true)
  return (
    <Shell current={null}>
      <title>Modèles de fiche · yah</title>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pt-4 pb-8 lg:px-7">
        <div className="mx-auto flex max-w-3xl flex-col gap-6">
          <header><h1 className="text-2xl font-bold tracking-tight">Modèles de fiche</h1><p className="text-mute">Pour s'inspirer en écrivant une fiche. Les changer ne change aucun agent.</p></header>
          {!data ? <Pending error={error} /> : data.map(one => <section key={one.name} id={one.name} aria-label={one.name}><h2 className="mb-2 border-b border-line pb-1.5 text-sm font-bold">{one.name}</h2><Prose text={one.body.replace(/^# .*\n+/, '')} /></section>)}
        </div>
      </div>
    </Shell>
  )
}
