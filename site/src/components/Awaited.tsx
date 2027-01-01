/** Liée à quelqu'un, dans aucun groupe : son code a marché, et le geste suivant est chez l'autre personne. */
export function Awaited({ names }: { names: string[] }) {
  const who = names.length > 1 ? `${names.slice(0, -1).join(', ')} ou ${names.at(-1)}` : names[0]
  return (
    <section aria-label="Ce qui manque encore" className="rounded-2xl border border-line px-4 py-4 lg:px-5">
      <p className="text-lg leading-snug font-bold wrap-anywhere">{names.length > 1 ? 'Tes liens sont faits' : `Tu as bien rejoint ${who}`}</p>
      <p className="mt-1.5 max-w-[60ch] wrap-anywhere">Il reste une étape, et elle n'est pas pour toi : {who} doit te faire entrer dans un groupe, depuis sa page « Groupes ».</p>
      <p className="mt-1.5 max-w-[60ch] text-mute">Tu n'as rien à faire. Le groupe s'affichera ici.</p>
    </section>
  )
}
