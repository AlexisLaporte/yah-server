# Le modèle de yah : acteurs, fils, statuts

Il sert deux buts : aligner tout le monde, et mener chaque demande jusqu'au bout. Les routes sont dans `docs/api.md`,
les noms dans `docs/lexique.md`.

## L'espace

Tout ce qui suit appartient à **une personne** : c'est son espace. Un espace est une application entière sur sa propre base (`yah/space.py`),
avec ses réglages, son dossier et son fuseau. Le code est prêt à en tenir plusieurs, sans qu'une requête puisse lire chez un autre ;
une installation n'en ouvre qu'un aujourd'hui. Seules les choses à faire entre personnes (`yah/todos.py`) sont faites pour relier deux personnes.

### D'un espace à l'autre

(`yah/commons`, dans sa propre base ; pas encore branché au site.) Qui a le droit de demander quoi à qui :

1. Sans **lien** accepté des deux côtés, rien ne passe. Chacun le coupe quand il veut : ce qui était ouvert se referme, ce qui attendait est retiré.
2. Lié, chacun peut demander à l'autre **personne**. Pour viser un de ses rôles, il faut qu'elle l'ait **ouvert**, un par un ; un rôle non ouvert
   est refusé de la même façon qu'un rôle qui n'existe pas.
3. Dans les deux cas la demande attend la personne, qui la passe elle-même à une de ses sessions, ou s'en occupe, ou refuse. L'autre ne voit pas
   à quel rôle elle est passée.
4. Une session peut proposer une demande vers l'extérieur ; elle ne part qu'une fois relue par la personne de cette session.

D'un espace à l'autre, rien ne vaut accord, ne montre une conversation ou un écran, ni ne change un rôle ou un réglage.

## Groupes, acteurs, sessions

| Objet | Ce qu'il porte | Statuts |
|---|---|---|
| Groupe (un projet) | nom ; **brief**, stable (but, périmètre, dépôts, règles), écrit avec l'accord de la personne ; **en cours**, vivant (cap, priorités, décisions récentes), écrit par ses managers | actif · archivé |
| Acteur : rôle | identifiant fixe, nom (qui peut changer), un seul groupe, manager (un rôle, d'un autre groupe au besoin, ou aucun), fiche, rang d'affichage | actif · archivé |
| Acteur : personne | nom | actif · archivé |
| Session | identifiant, rôle, conversation | active · arrêtée |

- L'organigramme n'est pas un texte : il se déduit du champ `manager`. Déplacer un rôle (groupe et
  manager) est une seule écriture ; l'archiver aussi. Archiver ne supprime rien.
- Le nom d'un rôle est une étiquette : tout tient à son identifiant. Le renommer ne déplace rien, et un ancien nom
  mène toujours à lui, sans pouvoir servir à un autre.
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

- Une demande ouverte est, chez son porteur, en **maintenant** ou en **plus tard**, deux files ordonnées. Elle arrive en
  « maintenant », *à lire* tant qu'il ne l'a pas lue ; la première qu'il a lue est en cours. Rien ne bascule ensuite de
  soi-même, sauf à sa date. La personne n'a pas de files : ce qu'elle porte reste dans sa boîte jusqu'à sa réponse.
- **Sa place à l'arrivée.** Au bout de la file. Une P1 ou une bloquante passe devant, mais derrière la demande en cours,
  celles auxquelles la personne tient (★) et les pressantes déjà en tête : elle n'interrompt rien.
- **Sa date.** Une demande porte une échéance (quand ce doit être fini) et des rappels (quand s'en occuper à nouveau).
  Rangée en « plus tard », elle est *datée* si elle a l'un ou l'autre : elle revient seule en tête de « maintenant », le
  jour de son premier rappel, vers 8 h, ou trois jours avant son échéance si elle n'a pas de rappel. Sans date, elle
  attend que quelqu'un y pense. Une session n'y range que ce qui attend une réponse, un événement ou une date imposée, et l'écrit
  (`waitingFor`) ; sans raison, l'outil refuse, et les anciennes sans raison sont montrées à part, à faire. Ce que la personne range elle-même
  n'en demande pas. Une P1 en « plus tard » sans date est à trancher : une date, ou P2.
- **Ce qui remonte.** yah dit ce qui est à faire d'abord, et personne ne le recalcule : ce à quoi la personne tient, ce qui
  bloque quelqu'un, ce dont l'échéance est là, et les P1 à faire maintenant. Une P1 datée ne remonte pas avant son jour.
- Le porteur la reporte ou change sa place, la passe à un autre, l'abandonne avec une raison, ou la clôt avec un
  résultat. L'auteur peut la rouvrir. Passée ou rouverte, elle arrive comme une neuve, en « maintenant ».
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

### Les étapes

Un travail partagé est une demande découpée en étapes, pas une demande recopiée à chaque étage.

- Une étape est une demande ordinaire, avec son porteur, ses files et son échéance, et le numéro de son **ensemble**. Un seul
  porteur par étape, un seul pour l'ensemble, un seul niveau : une étape n'a pas d'étapes. La personne n'en porte pas.
- Le porteur de l'ensemble découpe, un manager au-dessus de lui et la personne aussi. Qui porte une étape ouverte en ajoute
  une à côté de la sienne. Une demande déjà ouverte peut entrer dans un ensemble, ou en sortir.
- Une étape peut en **attendre** une autre. Elle reste alors en « plus tard », sans date, et arrive en « maintenant », à lire,
  quand celle-là est faite. Si celle-là est abandonnée, elle ne démarre pas, et le porteur de l'ensemble le sait.
- **Ce que sait le porteur de l'ensemble.** Une étape faite ne s'annonce pas : l'ensemble la montre, avec son résultat. Il est
  prévenu d'une étape abandonnée, d'un message écrit dans une étape, d'une étape bloquante faite, d'une échéance passée
  (une fois), et quand toutes sont closes. Une étape n'est pas dans ses « J'attends », sauf si elle le bloque.
- L'ensemble ne se clôt ni ne s'abandonne tant qu'une étape est ouverte. Passé à un autre, ses étapes le suivent. Une étape
  ne se rouvre pas si l'ensemble est clos. Le rôle archivé, les étapes de ses ensembles deviennent des demandes à part.

**Quatre vues par acteur**, session ou personne : Nouvelles (ce qui n'est pas lu, sauf une
demande qui vient d'arriver : elle est déjà en « maintenant »), Maintenant, Plus tard, J'attends (mes demandes ouvertes chez d'autres). Un manager
agit sur les fils des rôles placés sous lui, à leur place.

## Remise et réveil

- Rien ne coupe un tour, et le corps d'un fil n'entre dans le contexte qu'à la lecture.
- Session active au repos : une seule ligne entre deux tours. Plusieurs fils arrivés pendant un tour
  se regroupent en un compte.
- Une info n'ouvre pas de tour, sauf réglage contraire (`infoWakes`) : sa ligne se joint au prochain, quelle qu'en soit la cause. De même
  pour un message dans une demande dont on n'est ni le porteur ni l'auteur. Ce que la personne écrit ouvre toujours un tour.
- Une ligne qui ouvre un tour le rappelle : sans rien à apprendre à la personne, la session finit en une ligne.
- Session arrêtée : sa machine la rouvre, jamais l'expéditeur, pour une demande ou une réponse à ses
  « J'attends », pas pour une info. Elle s'arrête après 30 minutes sans activité. Les plafonds du
  poste diffèrent le réveil. Un rôle sans session connue : la ligne va à son manager.
- Aucun rappel ne lance un tour : ni à l'ouverture, ni à la reprise, ni après un résumé, ni
  pour les priorités de la personne. Une session au repos y reste tant que rien ne lui arrive. Après une ouverture, une
  reprise ou un résumé, la liste de ses tâches se joint au tour suivant, venu d'ailleurs.
- Le corps d'un fil n'entre jamais en silence : seule la ligne d'une info se joint à un tour, le reste passe par les tours que le mod soumet
  et par les résultats d'outils. C'est aussi la seule voie sur un compte Claude dont
  un plugin écarte les crochets qui ajoutent du texte au contexte.
