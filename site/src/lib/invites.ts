/** Sous quelle clé se garde une adresse tapée pour inviter. */
export const INVITES = 'yah:inviter:'
/** Les adresses tapées s'effacent quand elle se déconnecte. */
export const forgetInvites = () => Object.keys(sessionStorage).filter(one => one.startsWith(INVITES)).forEach(one => sessionStorage.removeItem(one))
