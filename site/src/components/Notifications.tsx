import { useEffect, useState } from 'react'
import { post } from '@/api/client'
import { Button } from '@/components/ui/button'

export const bytes = (text: string) => Uint8Array.from(atob((text + '='.repeat((4 - (text.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')), one => one.charCodeAt(0))
export const held = async () => (await navigator.serviceWorker.ready).pushManager.getSubscription()

/** Les notifications de cet appareil-ci, comme le faisait yah/static/push.js. */
export function Notifications({ pushKey }: { pushKey: string | null }) {
  const isAble = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
  const [isOn, setIsOn] = useState<boolean | null>(null), [said, setSaid] = useState('')
  const look = async () => setIsOn(!!(await held()))
  useEffect(() => { if (isAble && pushKey) void look() }, [isAble, pushKey])
  const run = (work: () => Promise<void>) => async () => {
    try { setSaid(''); await work(); await look() } catch (error) { setSaid(`Échec : ${(error as Error).message}`) }
  }
  const turnOn = run(async () => {
    if (await Notification.requestPermission() !== 'granted') { setSaid('Refusées dans ce navigateur : à rouvrir dans ses réglages du site.'); return }
    const made = await (await navigator.serviceWorker.ready).pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(pushKey!) })
    await post('/push/subscriptions', { ...made.toJSON(), label: navigator.userAgent.slice(0, 200) })
  })
  const test = run(async () => { await post('/push/test', { endpoint: (await held())!.endpoint }); setSaid('Essai envoyé : il arrive dans quelques secondes.') })
  const turnOff = run(async () => {
    const found = await held()
    if (!found) return
    await post('/push/subscriptions/remove', { endpoint: found.endpoint })
    await found.unsubscribe()
  })
  return (
    <div className="flex flex-col gap-2">
      <b>Notifications sur cet appareil</b>
      {!pushKey ? <p className="text-sm text-mute">Elles ne sont pas encore configurées sur le serveur.</p>
        : !isAble ? <p className="text-sm text-mute">Ce navigateur n'en reçoit pas. Sur iPhone : ajoute yah à l'écran d'accueil (Partager, puis Sur l'écran d'accueil), et ouvre-le de là.</p>
          : isOn !== null && (
            <>
              <p className="text-sm text-mute">{isOn ? "Activées : les demandes qui t'attendent y arrivent, hors pause." : 'Coupées.'}</p>
              <div className="flex flex-wrap gap-2">{isOn ? <><Button onClick={test}>Envoyer un essai</Button><Button variant="ghost" onClick={turnOff}>Couper</Button></> : <Button variant="primary" onClick={turnOn}>Activer</Button>}</div>
            </>
          )}
      {said && <p role="status" className="text-sm">{said}</p>}
    </div>
  )
}
