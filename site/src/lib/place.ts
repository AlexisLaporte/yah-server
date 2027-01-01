/** L'organisation nommée dans l'adresse (« /o/atelier »), à remettre devant toute adresse d'un espace ; vide sans préfixe (docs/api.md). */
export const placeOf = (path: string): string => /^\/o\/[^/]+(?=\/|$)/.exec(path)?.[0] ?? ''
export const PLACE = placeOf(location.pathname)

// Les adresses du service en ligne, communes à toutes les organisations : elles n'ont pas de préfixe.
// Sous /projets, seuls ces gestes sont au service ; /projets/nouveau est une page de l'espace.
const COMMON = /^\/((api\/(groupes|membres|organisations|compte|chez)|compte|personnes|groupes|entrer|sortir)(?=[/?#]|$)|projets(\/(creer|ajouter|geste|membres))?(?=[?#]|$))/
export const placed = (path: string, place = PLACE): string => (COMMON.test(path) ? path : place + path)
/** L'adresse d'une page, pour un <a> ou un formulaire ; <Link> la place seul. */
export const at = (href: string): string => placed(href)

/** Les nouveaux écrans, que le serveur allume (YAH_SCREENS, yah/routes/site.py). */
export const hasScreens = (): boolean => document.documentElement.dataset.screens?.startsWith('new') === true
/** Le second lot (YAH_SCREENS_SUITE) : la fiche d'un agent et le reste. */
export const hasSuite = (): boolean => document.documentElement.dataset.screens?.startsWith('new suite') === true
/** Les dernières pages (YAH_SCREENS_END) : activité, recherche, état des appareils. */
export const hasEnd = (): boolean => document.documentElement.dataset.screens?.startsWith('new suite end') === true
/** La mise en page à menu de côté, liste et panneau (YAH_SCREENS_SIDE). */
export const hasSide = (): boolean => document.documentElement.dataset.screens?.startsWith('new suite end side') === true
/** Le graphe des agents, troisième vue de leur page (YAH_SCREENS_GRAPH). */
export const hasGraph = (): boolean => document.documentElement.dataset.screens === 'new suite end side graph'
