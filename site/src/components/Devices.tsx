import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { get, post } from '@/api/client'
import type { components } from '@/api/schema'
import { Button } from '@/components/ui/button'
import { PLACE } from '@/lib/place'
import { dayOf } from '@/lib/time'
import { dayText } from '@/lib/todos'
import { bytes, held } from './Notifications'

export type Device = components['schemas']['Device']

/** L'empreinte sous laquelle le serveur connaît une inscription. */
export const fingerprint = async (endpoint: string) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(endpoint)))].map(one => one.toString(16).padStart(2, '0')).join('')

const isSameKey = (held: ArrayBuffer | null, wanted: Uint8Array) => !!held && held.byteLength === wanted.length && new Uint8Array(held).every((one, at) => one === wanted[at])

export function deviceName(label: string | null): string {
  const found = (names: [RegExp, string][]) => names.find(([sign]) => sign.test(label ?? ''))?.[1]
  const system = found([[/iPhone/, 'iPhone'], [/iPad/, 'iPad'], [/Android/, 'Android'], [/Mac OS/, 'Mac'], [/Windows/, 'Windows'], [/Linux/, 'Linux']])
  const browser = found([[/Edg\//, 'Edge'], [/Firefox\//, 'Firefox'], [/Chrome\//, 'Chrome'], [/Safari\//, 'Safari']])
  return [system, browser].filter(Boolean).join(', ') || label || 'Appareil sans nom'
}

/** Une autre organisation envoie-t-elle aussi à ce navigateur ? Dans le doute, oui : on ne coupe pas ce qu'on n'a pas pu lire. */
async function isUsedElsewhere(id: string): Promise<boolean> {
  try {
    const organisations = await get<{ href: string; isHome: boolean }[]>('/api/organisations')
    const others = organisations.filter(one => (PLACE ? decodeURIComponent(one.href) !== decodeURIComponent(PLACE) : !one.isHome))
    const read = await Promise.all(others.map(async one => {
      const response = await fetch(`${one.href}/api/settings`, { redirect: 'manual' })
      return !response.ok || ((await response.json()) as { devices: Device[] }).devices.some(it => it.id === id)
    }))
    return read.some(Boolean)
  } catch { return true }
}

/** Les notifications : ce que reçoit cet appareil dans cette organisation, et les autres appareils inscrits. */
export function Devices({ pushKey, devices }: { pushKey: string | null; devices: Device[] }) {
  const isAble = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window, client = useQueryClient()
  // `undefined` : pas encore lu ; `null` : ce navigateur n'est inscrit nulle part.
  const [mine, setMine] = useState<string | null>(), [said, setSaid] = useState(''), [isBusy, setIsBusy] = useState(false)
  const look = async () => { const found = await held(); setMine(found ? await fingerprint(found.endpoint) : null) }
  useEffect(() => { if (isAble && pushKey) void look() }, [isAble, pushKey])
  const run = (work: () => Promise<void>) => async () => {
    setIsBusy(true)
    try { setSaid(''); await work() } catch (error) { setSaid(`Échec : ${(error as Error).message}`) }
    await client.invalidateQueries({ queryKey: ['settings'] })
    if (isAble) await look()
    setIsBusy(false)
  }
  /** Désinscrire le navigateur coupe aussi les organisations qui s'en servaient : on le dit. */
  const drop = async (old: PushSubscription) => {
    const isShared = await isUsedElsewhere(await fingerprint(old.endpoint))
    await old.unsubscribe()
    if (isShared) setSaid("Tes autres organisations qui envoyaient à cet appareil sont à réactiver aussi, chacune dans ses réglages.")
  }
  const subscribe = async () => {
    if (await Notification.requestPermission() !== 'granted') throw new Error('refusées dans ce navigateur, à rouvrir dans ses réglages du site')
    // Une inscription faite avec une autre clé empêche d'en faire une neuve.
    const old = await held()
    if (old && !isSameKey(old.options.applicationServerKey, bytes(pushKey!))) await drop(old)
    const made = await (await navigator.serviceWorker.ready).pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(pushKey!) })
    await post('/push/subscriptions', { ...made.toJSON(), label: navigator.userAgent.slice(0, 200) })
  }
  const here = devices.find(one => one.id === mine)
  const renew = run(async () => { const old = await held(); if (old) await drop(old); await post('/push/subscriptions/remove', { id: here!.id }); await subscribe() })
  const test = run(async () => { await post('/push/test', { endpoint: (await held())!.endpoint }); setSaid('Essai envoyé : il arrive dans quelques secondes.') })
  const turnOff = run(async () => {
    const found = await held()
    if (!found) return
    const isShared = await isUsedElsewhere(here!.id)
    await post('/push/subscriptions/remove', { endpoint: found.endpoint })
    if (!isShared) await found.unsubscribe()
  })
  const others = devices.filter(one => one !== here)
  return (
    <div className="flex flex-col gap-2">
      <b>Notifications sur cet appareil</b>
      {!pushKey ? <p className="text-sm text-mute">Elles ne sont pas encore configurées sur le serveur.</p>
        : !isAble ? <p className="text-sm text-mute">Ce navigateur n'en reçoit pas. Sur iPhone : ajoute yah à l'écran d'accueil (Partager, puis Sur l'écran d'accueil), et ouvre-le de là.</p>
          : mine !== undefined && (
            <>
              {here?.isRefused ? <p role="alert" className="text-sm font-semibold text-fail">Cet appareil ne reçoit plus rien : le dernier envoi n'est pas parti.</p>
                : <p className="text-sm text-mute">{here ? "Activées : les demandes qui t'attendent y arrivent, hors pause." : 'Coupées.'}</p>}
              <div className="flex flex-wrap gap-2">
                {!here ? <Button variant="primary" disabled={isBusy} onClick={run(subscribe)}>Activer</Button>
                  : <>{here.isRefused ? <Button variant="primary" disabled={isBusy} onClick={renew}>Réactiver</Button> : <Button disabled={isBusy} onClick={test}>Envoyer un essai</Button>}<Button variant="ghost" disabled={isBusy} onClick={turnOff}>Couper</Button></>}
              </div>
            </>
          )}
      {others.length > 0 && (
        <div>
          <h3 className="mt-2 border-b border-line pb-1.5 text-[13px] font-bold">{here ? 'Autres appareils' : 'Appareils inscrits'}</h3>
          <ul>{others.map(one => (
            <li key={one.id} className="flex min-h-14 flex-wrap items-center gap-x-3 border-b border-hair py-2">
              <span className="min-w-0 flex-1"><b className="block wrap-anywhere">{deviceName(one.label)}</b>
                <span className="text-[13px] text-mute">inscrit {dayText(dayOf(new Date(one.since)))}{one.isRefused && <span className="font-semibold text-fail"> · ne reçoit plus rien</span>}</span></span>
              <button type="button" disabled={isBusy} onClick={run(() => post('/push/subscriptions/remove', { id: one.id }))} aria-label={`Retirer ${deviceName(one.label)}`} className="min-h-11 text-sm font-semibold text-fail hover:underline">Retirer</button>
            </li>
          ))}</ul>
        </div>
      )}
      {said && <p role="status" className="text-sm">{said}</p>}
    </div>
  )
}
