import { forgetInvites } from '@/lib/invites'
import type { ReactNode } from 'react'
import { type Account, useAccount, useAccountAct, useLeaveEverywhere } from '@/api/account'
import { Refused } from '@/components/Refused'
import { Frame, Pending } from '@/components/Shell'
import { Button } from '@/components/ui/button'
import { at } from '@/lib/place'
import { dayOf } from '@/lib/time'
import { dayText } from '@/lib/todos'

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section aria-label={title} className="flex flex-col gap-2"><h2 className="border-b border-line pb-1.5 text-sm font-bold">{title}</h2>{children}</section>
)
const Row = ({ children }: { children: ReactNode }) => <div className="flex min-h-13 flex-wrap items-center justify-between gap-3 border-b border-hair py-1.5">{children}</div>
const More = ({ to, children }: { to: string; children: ReactNode }) => <a href={at(to)} className="flex min-h-11 items-center font-semibold hover:underline">{children} ›</a>

function mailSaid({ address, isOn }: NonNullable<Account['mail']>): ReactNode {
  if (!isOn) return 'Arrêté : aucun e-mail ne part.'
  return address ? <>Un par heure au plus, à <b className="wrap-anywhere">{address}</b>, seulement s'il y a du nouveau : une tâche pour toi, ou une réponse à tes demandes.</>
    : "Aucun e-mail ne part encore : yah n'a pas ton adresse. Déconnecte-toi, puis reconnecte-toi, pour qu'il la prenne."
}

/** Son compte : ses assistants, son récapitulatif et ses connexions. Aussi pour une personne sans espace à elle. */
export function AccountPage() {
  const { data: account, error } = useAccount(), act = useAccountAct(), mail = useAccountAct(), leave = useLeaveEverywhere(), today = dayOf(new Date())
  if (!account) return <Frame current={null} count={0} hasAccount isGuest><Pending error={error} /></Frame>
  return (
    <Frame current={null} count={0} name={account.name} hasAccount isGuest={!account.hasSpace}>
      <title>Ton compte · yah</title>
      <div className="flex-1 overflow-y-auto"><div className="mx-auto flex w-full max-w-[640px] flex-col gap-7 px-4 py-5 lg:px-6">
        <h1 className="text-xl font-bold tracking-tight lg:text-2xl">Ton compte</h1>
        {account.hasSpace ? (
          <>
            <Section title="Tes assistants">
              <p className="text-sm">Un assistant ouvert lit tes choses à faire, en ajoute et en clôt. Il ne voit ni tes sessions, ni tes messages, et n'approuve rien. Ce qu'il lit part chez son éditeur. Adresse à lui donner : <code className="wrap-anywhere">{account.assistantAddress}</code></p>
              {!account.assistants.length && <p className="text-mute">Aucun assistant possible pour l'instant.</p>}
              {account.assistants.map(one => (
                <Row key={one.client}>
                  <span><b>{one.name}</b> <span className="text-[13px] text-mute">{one.since ? `ouvert · ${dayText(dayOf(new Date(one.since)), today)}` : 'fermé'}</span></span>
                  <Button aria-label={`${one.since ? 'Fermer' : 'Ouvrir'} ${one.name}`} disabled={act.isPending} onClick={() => act.mutate({ client: one.client, isOpen: !one.since })}>{one.since ? 'Fermer' : 'Ouvrir'}</Button>
                </Row>
              ))}
              <Refused error={act.error} />
            </Section>
            <Section title="Les autres"><More to="/personnes">Les personnes à qui tu es lié, et ce que vous vous demandez</More><More to="/projets">Les groupes que tu partages</More></Section>
            <Section title="yah"><More to="/reglages">Notifications, pause et réglages</More></Section>
          </>
        ) : <More to="/groupes">Tes groupes</More>}
        {account.mail && (
          <Section title="Récapitulatif par e-mail">
            <Row><span className="min-w-0 flex-1 basis-60 text-sm">{mailSaid(account.mail)}</span><Button disabled={mail.isPending} onClick={() => mail.mutate({ isOn: !account.mail?.isOn })}>{account.mail.isOn ? 'Arrêter' : 'Reprendre'}</Button></Row>
            <Refused error={mail.error} />
          </Section>
        )}
        <Section title="Tes connexions">
          <div className="flex flex-wrap gap-2">
            <form method="post" action={at('/sortir')} onSubmit={forgetInvites}><Button type="submit">Se déconnecter</Button></form>
            <Button disabled={leave.isPending || leave.isSuccess} onClick={() => leave.mutate()}>Se déconnecter partout</Button>
          </div>
          {leave.data && !leave.data.areDevicesSilent && <p role="alert" className="text-sm text-fail">Tu es déconnecté partout, mais tes appareils reçoivent encore des notifications : <a href={at('/entrer')} className="font-semibold underline">reconnecte-toi</a> et recommence.</p>}
          <Refused error={leave.error} />
        </Section>
      </div></div>
    </Frame>
  )
}
