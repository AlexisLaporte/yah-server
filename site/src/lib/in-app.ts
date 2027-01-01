import { useEffect } from 'react'
import { useNavigate } from 'react-router'
import { hasEnd, PLACE } from './place'

// Les écrans que l'application sait montrer seule (main.tsx).
const SCREENS = /^\/(a-faire(\/\d+)?|compte|groupes\/(chez|tache)|equipe(\/[^/]+(\/fiche)?)?|groupe(\/[^/]+(\/agent)?)?|conversation\/[^/]+|taches(\/\d+)?|reglages|archives|recherche|modeles|ecran\/[^/]+)$/
// Les anciennes adresses d'un groupe, que le serveur ne ferait que renvoyer vers le nouvel écran.
const MOVED: [RegExp, string][] = [[/^\/projet\/([^/]+)\/role$/, '/groupe/$1/agent'], [/^\/projet\/([^/]+)$/, '/groupe/$1']]

/** Où mène une adresse sans recharger la page ; `null` : la page est au serveur, ou dans une autre organisation. */
export function inApp(url: URL, place = PLACE): string | null {
  if (url.origin !== location.origin || (place && !url.pathname.startsWith(`${place}/`))) return null
  const path = MOVED.reduce((now, [old, next]) => now.replace(old, next), url.pathname.slice(place.length))
  return SCREENS.test(path) ? path + url.search + url.hash : null
}

/** Un lien ou une recherche écrits sans <Link> changent d'écran eux aussi sans recharger la page. */
export function useInApp() {
  const navigate = useNavigate()
  useEffect(() => {
    if (!hasEnd()) return
    const go = (event: Event, url: URL) => {
      const to = inApp(url)
      if (to === null) return
      event.preventDefault()
      void navigate(to)
    }
    const click = (event: MouseEvent) => {
      const link = (event.target as Element).closest?.('a[href]')
      if (!(link instanceof HTMLAnchorElement) || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      if (link.target || link.hasAttribute('download') || link.getAttribute('href')!.startsWith('#')) return
      go(event, new URL(link.href))
    }
    const submit = (event: SubmitEvent) => {
      const form = event.target as HTMLFormElement
      if (event.defaultPrevented || form.method !== 'get') return
      const url = new URL(form.action)
      url.search = new URLSearchParams(new FormData(form) as unknown as Record<string, string>).toString()
      go(event, url)
    }
    document.addEventListener('click', click)
    document.addEventListener('submit', submit)
    return () => { document.removeEventListener('click', click); document.removeEventListener('submit', submit) }
  }, [navigate])
}
