export class Refusal extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

function said(body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return 'donnée refusée'
  return (detail as { message?: string } | undefined)?.message ?? 'yah ne répond pas comme prévu'
}

/** L'API de la personne. Sa connexion expirée, l'entrée répond 401 ou renvoie ailleurs : une lecture recharge la page, qui
 * mène à l'entrée ; une écriture le dit, pour ne pas perdre ce qui est tapé. */
async function call<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method, redirect: 'manual',
    ...(body === undefined ? {} : { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } }),
  })
  if (response.type === 'opaqueredirect' || response.status === 401) {
    if (method === 'GET') location.reload()
    throw new Refusal(401, 'Ta connexion a expiré : recharge la page, ton texte est gardé.')
  }
  const answer: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new Refusal(response.status, said(answer))
  return answer as T
}

export const get = <T>(path: string) => call<T>('GET', path)
export const post = <T>(path: string, body: unknown) => call<T>('POST', path, body)
