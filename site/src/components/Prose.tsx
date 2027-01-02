import type { ComponentProps, ReactNode } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

type Of<T extends keyof React.JSX.IntrinsicElements> = ComponentProps<T> & { node?: unknown }
const title = ({ node: _, children }: Of<'h1'>) => <p role="heading" aria-level={3} className="font-bold">{children}</p>

/** L'adresse où mène un lien, si ses mots ne la disent pas : une session les écrit comme elle veut. */
function placeOf(href: string, children: ReactNode): string | null {
  if (typeof children === 'string' && children === href) return null
  try { return new URL(href, location.origin).host } catch { return href }
}

const COMPONENTS: Components = {
  // Un simple retour à la ligne compte, comme dans le terminal.
  p: ({ children }) => <p className="whitespace-pre-line">{children}</p>,
  h1: title, h2: title, h3: title, h4: title, h5: title, h6: title,
  ul: ({ children }) => <ul className="flex list-disc flex-col gap-1.5 pl-5">{children}</ul>,
  ol: ({ children, start }) => <ol start={start} className="flex list-decimal flex-col gap-1.5 pl-5">{children}</ol>,
  li: ({ children }) => <li className="*:mt-1.5 [&>p:first-child]:mt-0">{children}</li>,
  blockquote: ({ children }) => <blockquote className="flex flex-col gap-2 border-l-2 border-line pl-3 text-mute">{children}</blockquote>,
  code: ({ children }) => <code className="rounded bg-card px-1 py-0.5 font-mono text-[0.9em]">{children}</code>,
  pre: ({ children }) => <pre className="overflow-x-auto rounded-lg bg-card p-3 text-[13px] [&>code]:p-0 [&>code]:text-[1em]">{children}</pre>,
  hr: () => <hr className="border-line" />,
  table: ({ children }) => <div className="overflow-x-auto"><table className="text-left text-sm">{children}</table></div>,
  th: ({ children }) => <th className="border-b border-line py-1.5 pr-4 align-top font-semibold">{children}</th>,
  td: ({ children }) => <td className="border-b border-hair py-1.5 pr-4 align-top">{children}</td>,
  a: ({ children, href }) => {
    const place = href ? placeOf(href, children) : null
    return href ? <><a href={href} title={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">{children}</a>{place && <span className="text-mute"> ({place})</span>}</> : <>{children}</>
  },
  // Une image serait chargée depuis un site que la session choisit : seul son texte s'affiche.
  img: ({ alt }) => <>{alt}</>,
}

/** Le texte d'une session, mis en forme. Il n'est pas sûr : son HTML s'affiche tel quel, jamais interprété, et rien ne se
 * charge d'ailleurs. */
export function Prose({ text }: { text: string }) {
  return (
    <div className="flex max-w-2xl flex-col gap-3 wrap-anywhere">
      <Markdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>{text}</Markdown>
    </div>
  )
}
