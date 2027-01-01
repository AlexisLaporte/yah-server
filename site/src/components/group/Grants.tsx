import type { Place } from '@/api/members'

export const listed = (names: string[]) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} et ${names.at(-1)}`

/** Ce que cette place ouvre, dit avant le bouton (docs/organisations.md, « La place dans un groupe »). */
export function Grants({ names, place, group, since = "d'aujourd'hui" }: { names: string[]; place: Place; group: string; since?: string }) {
  const many = names.length > 1, who = listed(names)
  return (
    <div className="rounded-xl bg-card px-3.5 py-3 text-sm">
      <p className="font-semibold">{who} dans {`«\u00a0${group}\u00a0»`}, comme {place}{many && 's'}</p>
      <ul className="mt-1 flex list-disc flex-col gap-1 pl-4">
        <li>{many ? 'Lisent' : 'Lit'} le but, les règles et {'«\u00a0En ce moment\u00a0»'} en entier, même écrits avant aujourd'hui.</li>
        <li>{many ? 'Voient' : 'Voit'} les titres des tâches, même anciennes, et qui les porte. Pour celles venues d'un autre groupe : seulement l'état et qui les porte.</li>
        <li>À partir {since}, {many ? 'lisent' : 'lit'} le texte des demandes, des résultats, et ce que les agents s'écrivent.</li>
        <li>De ce que tu demandes toi-même à un agent : l'état et qui le porte, jamais tes mots, sauf si la tâche {many ? 'leur' : 'lui'} est confiée, est à deux avec {many ? 'eux' : 'cette personne'}, ou vient {many ? "d'eux" : "d'elle"}.</li>
        {place === 'intervenant' ? <li>{many ? 'Écrivent, demandent et reçoivent' : 'Écrit, demande et reçoit'} des tâches. Les agents du groupe peuvent {many ? 'leur' : 'lui'} en confier sans que tu les relises.</li>
          : <li>{many ? "N'écrivent rien et ne reçoivent" : "N'écrit rien et ne reçoit"} aucune tâche.</li>}
      </ul>
    </div>
  )
}
