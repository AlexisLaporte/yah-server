import { TaskLink } from '@/components/task/TaskLink'
import { type Question, useAnswer } from '@/api/queries'
import { shortNumber } from '@/lib/roles'
import { Button } from './ui/button'

/** Une demande du rôle à la personne : une des réponses proposées la clôt. Un autre texte se tape dans la boîte. */
export function QuestionCard({ question }: { question: Question }) {
  const answer = useAnswer()
  return (
    <section aria-label={question.subject} className="flex max-w-2xl flex-col gap-2.5 rounded-2xl border border-wait-dot p-3.5">
      <div>
        <p className="text-[13px] font-semibold text-wait">{question.blocking ? 'Bloqué sans ta réponse' : 'Attend ta réponse'} · {shortNumber(question.id)}</p>
        <h2 className="font-semibold">{question.subject}</h2>
      </div>
      <p className="wrap-anywhere whitespace-pre-wrap">{question.text}</p>
      <div className="flex flex-col gap-2">
        {question.options.map((option, choice) => (
          <Button key={option} variant={choice === 0 ? 'primary' : 'outline'} disabled={answer.isPending || answer.isSuccess}
            className="justify-start rounded-xl py-2 text-left whitespace-normal" onClick={() => answer.mutate({ id: question.id, upTo: question.upTo, choice })}>
            {option}
          </Button>
        ))}
        <TaskLink id={question.id} old="boite" className="flex min-h-11 items-center text-sm font-semibold">Répondre autre chose ›</TaskLink>
      </div>
      {answer.error && <p role="alert" className="text-sm text-fail">Pas envoyé : {answer.error.message}</p>}
    </section>
  )
}
