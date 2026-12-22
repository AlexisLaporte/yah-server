# Le modèle de yah : acteurs, fils, statuts

Il sert deux buts : aligner tout le monde, et mener chaque demande jusqu'au bout. Les routes sont dans `docs/api.md`,
les noms dans `docs/lexique.md`.

## Groupes, acteurs, sessions

| Objet | Ce qu'il porte | Statuts |
|---|---|---|
| Groupe (un projet) | nom ; **brief**, stable (but, périmètre, dépôts, règles), écrit avec l'accord de la personne ; **en cours**, vivant (cap, priorités, décisions récentes), écrit par ses managers | actif · archivé |
| Acteur : rôle | nom, un seul groupe, manager (un rôle, d'un autre groupe au besoin, ou aucun), fiche, rang d'affichage | actif · archivé |
| Acteur : personne | nom | actif · archivé |
| Session | identifiant, rôle, conversation | active · arrêtée |

- L'organigramme n'est pas un texte : il se déduit du champ `manager`. Déplacer un rôle (groupe et
  manager) est une seule écriture ; l'archiver aussi. Archiver ne supprime rien.
- Un groupe peut être réservé à une machine : c'est une borne de sécurité.
- La situation d'un rôle est dérivée, pas écrite : demande en cours, taille des files, « J'attends »
  et leur ancienneté, dernières clôtures avec leur résultat, activité de la session.

**Une session a trois axes** : active sur une machine d'exécution nommée (dans un tmux), ou arrêtée,
conversation gardée ; si elle est active, affichée ou non sur une ou plusieurs machines de rendu nommées ; si elle est active, son activité (au travail, t'attend, au repos) et depuis
quand. Les machines de rendu sont les `YAH_RENDU` des clients tmux attachés ; un client sans cette
variable est un rendu inconnu.

## Le fil

Un seul objet pour les messages et les tâches : un auteur, un destinataire, un sujet, des messages.

| | Info | Demande |
|---|---|---|
| Attend | une lecture | un travail ou une réponse, jusqu'à sa clôture |
| Destinataire | un acteur, un groupe, tout le monde | un acteur, ou un groupe : elle va alors à son manager |
| Porteur | aucun | un seul acteur |
| Champs propres | | priorité P1 à P3, échéance, rappels, lien, options de réponse, clé de sujet |
| Statuts | par destinataire : nouvelle · lue | ouverte · faite · abandonnée |

- Une demande ouverte est, chez son porteur, **nouvelle**, **maintenant** ou **plus tard**. Les deux
  files sont ordonnées ; la première de « maintenant » est en cours. Rien ne bascule de soi-même, sauf à sa date.
- **Sa date.** Une demande porte une échéance (quand ce doit être fini) et des rappels (quand s'en occuper à nouveau).
  Rangée en « plus tard », elle est *datée* si elle a l'un ou l'autre : elle revient seule en tête de « maintenant », le
  jour de son premier rappel, vers 8 h, ou trois jours avant son échéance si elle n'a pas de rappel. Sans date, elle
  attend que quelqu'un y pense. Une P1 en « plus tard » sans date est à trancher : une date, ou P2.
- **Ce qui remonte.** yah dit ce qui est à faire d'abord, et personne ne le recalcule : ce à quoi la personne tient, ce qui
  bloque quelqu'un, ce dont l'échéance est là, et les P1 à faire maintenant. Une P1 datée ne remonte pas avant son jour.
- Le porteur la range, la passe à un autre (elle y arrive en « nouvelle »), l'abandonne avec une
  raison, ou la clôt avec un résultat. L'auteur peut la rouvrir (elle repart en « nouvelle »).
- Une tâche à soi est une demande dont l'auteur est le porteur. Une question à la personne est une demande
  dont elle est le porteur.
- La clé de sujet refuse une seconde demande ouverte du même auteur au même porteur sur le même sujet.
- L'accusé de lecture est posé par le mod quand le corps entre dans le contexte, jamais par un geste.
- On écrit à un acteur, à un groupe ou à tout le monde (info seulement), jamais à une session : yah
  résout où chacun tourne. La session et la machine de l'auteur sont gardées pour la trace.
- Un changement de plan se dit au manager, qui décide et répercute.
- Les tâches tenues hors du harnais (GitHub, outil de projet d'un client) y restent : yah ne les copie ni
  ne les synchronise. La fiche du rôle dit où elles sont, comment les lire et lesquelles le concernent.
  Un fil n'existe que pour ce qu'un acteur prend en charge, avec le lien.

**Quatre vues par acteur**, session ou personne : Nouvelles (tout ce qui arrive ; l'agent décide quand
il lit et trie), Maintenant, Plus tard, J'attends (mes demandes ouvertes chez d'autres). Un manager
agit sur les fils des rôles placés sous lui, à leur place.

## Remise et réveil

- Rien ne coupe un tour, et le corps d'un fil n'entre dans le contexte qu'à la lecture.
- Session active au repos : une seule ligne entre deux tours. Plusieurs fils arrivés pendant un tour
  se regroupent en un compte.
- Session arrêtée : sa machine la rouvre, jamais l'expéditeur, pour une demande ou une réponse à ses
  « J'attends », pas pour une info. Elle s'arrête après 30 minutes sans activité. Les plafonds du
  poste diffèrent le réveil. Un rôle sans session connue : la ligne va à son manager.
- Le mod rappelle ses files à la session, par un tour qu'il soumet, à trois moments : à l'ouverture, à la
  reprise, et à la fin du tour qui suit un résumé du contexte.
- Rien n'est ajouté en silence au contexte pour les fils : ils passent par les tours que le mod soumet
  et par les résultats d'outils. C'est aussi la seule voie sur un compte Claude dont
  un plugin écarte les crochets qui ajoutent du texte au contexte.
