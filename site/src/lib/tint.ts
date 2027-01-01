/** Le nom d'un groupe dans sa couleur (docs/lexique.md) ; sans couleur, rien ne change. */
export const tint = (color?: string | null) => (color ? { color: `var(--g-${color})` } : undefined)
