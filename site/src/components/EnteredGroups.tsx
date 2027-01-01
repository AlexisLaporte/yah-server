import type { useEntered } from '@/api/queries'
import { tint } from '@/lib/tint'

/** Les groupes où une autre personne l'a fait entrer. */
export function EnteredGroups({ found: { data, error } }: { found: ReturnType<typeof useEntered> }) {
  if (error) return <p role="alert" className="my-4 text-sm text-fail">Les groupes où tu es entré n'ont pas pu être lus : {error.message}</p>
  if (!data?.entered.length) return null
  return (
    <section aria-label="Les groupes où tu es entré" className="mb-6 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
      {data.entered.map(it => (
        <a key={it.href} href={it.href} className="block rounded-2xl border border-line px-4 py-3.5 hover:border-ink">
          <b className="block text-[17px] break-words" style={tint(it.color)}>{it.group}</b><span className="text-mute">chez {it.owner}</span>
        </a>
      ))}
    </section>
  )
}
