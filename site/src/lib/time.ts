/** Depuis combien de temps : « à l'instant », « 25 min », « 7 h », « 5 j ». */
export function lasting(at: number, now = Date.now()): string {
  const minutes = Math.floor((now - at) / 60_000)
  if (minutes < 1) return "à l'instant"
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  return hours < 48 ? `${hours} h` : `${Math.floor(hours / 24)} j`
}

/** « 14:02 » aujourd'hui, « 21/12 14:02 » sinon. */
export function clock(at: number, now = Date.now()): string {
  const day = new Date(at), time = day.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  if (day.toDateString() === new Date(now).toDateString()) return time
  return `${day.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit' })} ${time}`
}

/** Le jour d'ici, « 2026-03-14 ». */
export const dayOf = (at: Date): string => `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, '0')}-${String(at.getDate()).padStart(2, '0')}`
