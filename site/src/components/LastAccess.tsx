/** À dire avant de fermer quelque chose à quelqu'un : avec son dernier accès, le lien né d'une invitation se coupe aussi (yah/entry_page.py, loosen). */
export const LastAccess = ({ name }: { name: string }) => <p className="text-sm">Si c'est le dernier accès de {name} et que votre lien vient d'une invitation, ce lien est coupé aussi : il faudra l'inviter de nouveau.</p>
