import { nextDay } from '@/lib/todos'

export type Day = { said: string; until: string }

const after = (iso: string, days: number): string => (days ? after(nextDay(iso), days - 1) : iso)

/** « 12 janvier », « 1er mars ». */
function long(iso: string): string {
  const [, month, day] = iso.split('-').map(Number)
  const name = new Date(2000, month! - 1, 1).toLocaleDateString('fr-FR', { month: 'long' })
  return `${day === 1 ? '1er' : day} ${name}`
}

/** Les jours que « Plus tard » propose ; deux choix qui tombent le même jour n'en font qu'un, le premier. */
export function laterDays(today: string, due: string | null): Day[] {
  const weekday = new Date(`${today}T12:00:00`).getDay()
  const days = [
    ...(due && due > today ? [{ said: `Le ${long(due)}, jour prévu`, until: due }] : []),
    { said: 'Demain', until: after(today, 1) },
    { said: 'Lundi', until: after(today, (8 - weekday) % 7 || 7) },
    { said: 'Dans une semaine', until: after(today, 7) },
  ]
  return days.filter((day, at) => days.findIndex(other => other.until === day.until) === at)
}
