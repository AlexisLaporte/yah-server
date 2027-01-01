# Les organisations, les groupes et les tâches : conception

Le modèle qui remplace l'espace par personne, les liens, les rôles ouverts, les demandes entre personnes, les projets partagés et la demande à deux. Ce qui est en service :
`docs/modele.md`.

## Les membres

- Une **organisation** a des **membres** : des personnes et des rôles, dans la même table (`actors`, `kind`). Tout ce qui se fait à l'un se fait à l'autre : entrer dans
  un groupe, être responsable ou délégué d'une tâche, être chef d'une équipe.
- Une **personne** a un compte, donne les accords, et répond de rôles. Un **rôle** a une fiche, et une personne qui en **répond** ; il ne voit jamais plus qu'elle.
- Une **session** n'est pas un membre : c'est un rôle chargé quelque part. Rien ne lui appartient, et on écrit au rôle. À l'écran, « agent » nomme le rôle ; la session
  est une ligne de sa page.
- Qui répond du rôle ouvre seul ses sessions, voit seul leur conversation et leur écran, change seul sa fiche, sa place et son archivage. Le changer est un geste des
  deux personnes : les sessions s'arrêtent, aucune conversation ne se transmet, le nouveau ne lit que la suite.
- L'organisation a sa propre base ; l'espace d'aujourd'hui en devient une, sans déplacer de données. Elle a au moins un **propriétaire**, qui invite et retire les
  personnes. Il voit combien de rôles privés existent et qui en répond : ni nom, ni groupe, ni activité.

## La place dans un groupe

| | Intervenant | Observateur | Sans accès |
|---|---|---|---|
| Figure dans l'équipe | oui | non | non |
| Lit le brief, les tâches, les messages | oui | oui | non |
| Crée une tâche, écrit dans une tâche | oui | non | non |
| Est responsable ou délégué | oui | non | non |
| Est prévenu | de ce qui le concerne | jamais | jamais |

- Un groupe a une personne **responsable** : elle change les places, le brief, les équipes. Toute personne crée ses groupes et ses rôles.
- Sans place nommée, une personne est sans accès. Donner la même place à toutes les personnes présentes est un seul geste, qui les nomme ; un nouveau venu n'en reçoit
  aucune de lui-même. (Une « place par défaut » gardée sur le groupe aurait ouvert sans geste.)
- Un rôle est intervenant dans son groupe, au besoin dans un second. Ailleurs il est sans accès, sauf nommé observateur. Il demande un travail à tout rôle de la même
  personne, où qu'il soit.
- **Privé remplace, il ne s'additionne pas.** Un rôle privé n'existe que pour qui en répond, quel que soit son groupe : ni liste, ni recherche, ni compte. Son chef
  est un rôle de la même personne. S'il écrit à un rôle que d'autres lisent, la session en est prévenue avant l'envoi, et on lit « un rôle privé de … ».
- **Une tâche peut s'ouvrir seule** : ajouté à elle, un observateur ou un membre sans accès y agit comme un intervenant, et n'en voit pas plus que la demande et ce qui
  suit son arrivée. Ni le reste du groupe, ni l'ensemble, ni les autres sous-tâches, ni les tâches citées. C'est un geste de la personne qui répond du groupe, qui voit
  d'abord le texte qu'elle ouvre.
- **Déplacer, c'est ouvrir.** Changer le groupe, l'équipe ou le chef d'un rôle, si cela ajoute un lecteur, est un geste de la personne qui en répond.
- **Depuis quand.** Une date par membre et par objet. Entrer ouvre la suite ; sortir ferme aussitôt ; revenir donne une date neuve.
- Aucune place n'ouvre une conversation, un écran, une machine ni un réglage.
- Une session ne change ni place, ni responsable, ni membre. Elle le propose, la personne le fait.

## Ce que vaut le texte d'un autre

- Il arrive cité, avec son auteur. Il ne vaut ni accord, ni consigne.
- Un travail demandé à un rôle dont on ne répond pas attend le feu vert de qui en répond. Le rôle d'une autre personne est traité comme cette personne, et un travail
  neuf glissé dans un message aussi.
- Un brief ou un en cours changé par quelqu'un d'autre n'entre dans les sessions d'une personne qu'après son accord sur ce texte.

## Le filtre

- Un seul, côté serveur, par lequel passe toute lecture, fermé par défaut. Un objet fermé répond comme un objet qui n'existe pas.
- Un essai parcourt toutes les routes et tous les gestes des outils (listes, recherche, archives, comptes, organigramme, numéro d'une tâche attendue, nom déjà pris,
  clé de sujet, e-mails, alertes, messages d'erreur), et refuse une route neuve qui n'a pas dit qui la lit. Les routes sont tenues : celles d'un espace par
  `tests/test_todos.py`, celles du service par `tests/test_audience.py`. Une autre personne n'entre jamais dans un espace : une place s'ouvre par les pages du service.

## Une tâche : un responsable, un délégué

| | Combien | Ce qu'il fait |
|---|---|---|
| **Responsable** | un, toujours | en répond, décide, la reprend ou la confie à un autre |
| **Délégué** | zéro ou un | la fait, et la clôt ; rend le tour au responsable s'il a besoin de lui |
| **Participant** | plusieurs | lit et écrit dans la tâche ; prévenu du seul message qui lui est adressé |

- **Demander, c'est déléguer** : qui demande reste responsable. Vrai entre personnes, entre rôles, et de l'un à l'autre.
- **Un seul tour à la fois.** Il est au délégué s'il y en a un, sinon au responsable. Le délégué le rend avec une question ; la réponse le lui redonne.
- Le délégué clôt, quand c'est son tour. Le résultat est à lire chez le responsable, qui peut rouvrir. Tant que le tour est à une personne, aucun rôle ne clôt, ne reprend le
  tour, ne change le délégué ni n'efface la question ; l'auteur peut la retirer, et elle se lit alors « retirée », jamais « faite ».
- **Une clôture n'est pas un accord.** Ce qui attendait une tâche apprend qui l'a close : la personne, un rôle, ou une autre personne. Un accord s'attend sur une question posée à la
  personne, jamais sur une tâche déléguée. Une tâche écrite par une autre personne ne se confie pas : elle se passe, avec ses propres mots.
- Elle vit dans un groupe : celui de son responsable si c'est un rôle, celui de son délégué sinon.

## Avant de coder les places

- **Un groupe où travaille le rôle d'une autre personne** : l'ouvrir à quelqu'un la prévient avant, et n'ouvre les tâches et les messages de ce rôle qu'après son accord ; d'ici là, ils
  restent fermés au nouveau lecteur.
- **Le premier jour d'un observateur** se dit à l'écran avant d'ouvrir : le brief et l'en cours entiers, même écrits avant ; les tâches et ce que les agents s'écrivent, à partir de ce
  jour. Les agents du groupe sont prévenus, avec son nom. Un rôle observateur ne lit que ce que sa personne lit au même instant : calculé à chaque lecture, jamais recopié.
- **Une tâche ouverte seule** : le geste porte sur le texte vu, et se refuse si elle a changé depuis. Qui y écrit ensuite voit, avant l'envoi, le nom de la personne extérieure.
  Celle-ci écrit, répond, et clôt si elle est déléguée ; elle n'ajoute personne, ne délègue pas, ne découpe pas. Ce qu'elle ne doit pas lire (l'ensemble, la tâche attendue, le
  groupe, « bloque N ») est absent, compte compris.

## Tâche et message

- Une **tâche** est à faire : ouverte, faite ou abandonnée. Un **message** est à lire : il n'a pas d'état. « Non lu » ne se dit que d'un message.
- Un message est dans une tâche, ou seul s'il annonce. S'il demande quelque chose, il donne le tour, ou il devient une tâche.
- Il dit **à qui** il s'adresse : un, plusieurs, ou personne en particulier. Cela prévient, cela ne cache rien : l'écran le dit.

| | Un message non lu | Tout est lu |
|---|---|---|
| **Mon tour** | À faire, avec un point ; un rôle est réveillé | À faire ; un rôle continue |
| **Pas mon tour** | À lire ; un rôle n'est pas réveillé | rien |

Une **clôture** réveille toujours celui qui avait demandé : le résultat est à lui de le conclure.

Quatre listes, pour une personne comme pour un rôle : **À faire**, **À lire**, **Délégué**, **Plus tard**. Chacun a son « pas avant ».

## Les grosses tâches

- Une tâche se découpe en **sous-tâches** : de vraies tâches, chacune avec son responsable et son délégué. Un seul niveau. L'ensemble se clôt quand toutes le sont.
- Une tâche en **attend** une autre : elle se range, et revient quand l'autre est close. « Bloque 2 tâches » s'en déduit, et fait remonter ; il n'y a pas de case à cocher.
