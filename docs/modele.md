# Le modèle de yah : acteurs, fils, statuts

Il sert deux buts : aligner tout le monde, et mener chaque demande jusqu'au bout. Les routes sont dans `docs/api.md`,
les noms dans `docs/lexique.md`.

## L'espace

Tout ce qui suit appartient à **une personne** : c'est son espace. Un espace est une application entière sur sa propre base (`yah/space.py`),
avec ses réglages, son dossier et son fuseau. Le code est prêt à en tenir plusieurs, sans qu'une requête puisse lire chez un autre ;
une installation
n'en ouvre qu'un ; le service en ligne (`yah/host.py`) en ouvre un par compte, derrière une seule adresse.

### D'un espace à l'autre

(`yah/commons`, dans sa propre base ; pages `/personnes` et `/projets` du service en ligne.) Qui a le droit de demander quoi à qui :

1. Sans **lien** accepté des deux côtés, rien ne passe. Chacun le coupe quand il veut : ce qui était ouvert se referme, ce qui attendait est retiré.
2. Lié, chacun peut demander à l'autre **personne**. Pour viser un de ses rôles, il faut qu'elle l'ait **ouvert**, un par un ; un rôle non ouvert
   est refusé de la même façon qu'un rôle qui n'existe pas.
3. Dans les deux cas la demande attend la personne, qui la passe elle-même à une de ses sessions, ou s'en occupe, ou refuse. L'autre ne voit pas
   à quel rôle elle est passée.
4. Une session peut proposer une demande vers l'extérieur ; elle ne part qu'une fois relue par la personne de cette session.

Un **projet partagé** (`yah/commons/shared.py`) est une même liste de tâches. La personne qui le crée y ajoute des personnes à qui elle est liée ; chacune y fait entrer
ses rôles, un par un. Là, et là seulement, une session écrit une tâche pour quelqu'un d'autre sans relecture, à son nom et dans une limite par jour. Dans l'autre sens rien ne
change : une tâche qu'une autre personne destine à une session attend que la sienne la lui confie, et lui arrive citée.

Un **humain d'un groupe** (`yah/humans.py`, éteint sans `YAH_HUMANS`) est une personne d'un autre compte, que celle de l'espace fait entrer dans un de ses groupes. Elle y porte des
demandes comme un rôle, y répond et les clôt ; une session du groupe, ou au-dessus de lui, lui en confie. Elle voit le titre, l'état et le porteur des demandes du
groupe, et le texte des demandes et des résultats écrits depuis son arrivée ; d'un rôle venu d'un autre groupe, rien d'avant sa venue, et l'y faire entrer demande l'accord
de la personne. Ce que la personne de l'espace écrit elle-même à un rôle lui reste fermé : par ses pages,
l'état et le porteur seuls ; à l'invite, et dans ses réponses, rien. Une session qui écrit là où elle lit en est prévenue. Ce qu'elle demande à une session attend la personne de l'espace. Couper le lien, ou la retirer du groupe, ferme aussitôt.

Sa **place** (`yah/members.py`) : intervenant, tout ce qui précède ; ou observateur (`YAH_PLACES=1`, éteint sinon) : il lit la même chose et n'écrit rien, ne porte rien, n'est jamais
prévenu. Changer de place rend ce qu'il portait, et n'ouvre ni ne ferme rien à lire. Chaque place a sa table : éteinte, ou servie par un yah plus ancien, celle d'observateur ferme le groupe.

Un **rôle privé** (`actors.is_private`, `yah/humans.py`) n'existe que pour la personne de l'espace. Un humain de son groupe ne lit ni son nom, ni ses tâches, ni ce qu'il écrit ; une
demande qui vient de lui se lit comme celle d'un autre groupe : son état, et qui la porte. Lui et un humain ne se rencontrent dans aucune tâche (`check_meeting`), et il ne devient privé
que s'il n'est connu d'aucune autre personne, ni dans une tâche ouverte, ni sur « Entre vous », ni dans un projet partagé. La personne seule le rend privé ou le montre, et le montrer n'ouvre
que la suite (`shown_at`). Une **tâche s'ouvre seule** (`yah/alone.py`, table `task_guests`, sous le même réglage) à une personne liée qui n'est pas du groupe : elle lit la demande et ce qui suit
son arrivée, y écrit, y répond, et la clôt si elle la porte à deux. Rien ne lui nomme le groupe, ses agents, ni une autre personne : les phrases que yah écrit lui-même dans la tâche sur qui la suit (`moves.CREW`) lui sont tues. La personne seule l'ouvre, sur le texte lu (`upTo`), ou la ferme ; les sessions
lisent, avant d'y écrire, le nom de qui la lit. Le filtre des rôles privés s'applique même quand `YAH_PLACES` est éteint ; avant de revenir à une version sans rôles privés, sortir ces rôles du groupe.

Une **demande à deux** (`yah/turns.py`, éteinte de même) est portée par un humain et un agent, et yah dit à qui est le tour : `assignee_key` est celui qui doit agir, `partner_key` l'autre, chez qui elle est
en attente. L'agent donne le tour (outil task, `turn`), avec les réponses qu'il propose (`options`, pour ce tour seulement) ; la réponse de l'humain, choisie ou écrite, le lui rend et le réveille. Sans `YAH_DELEGATES`, l'humain seul la clôt, et une session ne fait que retirer celle qu'elle a écrite.
**Responsable et délégué** (`YAH_DELEGATES=1`, éteint sinon ; docs/organisations.md) : à deux, l'humain répond de la demande et l'agent la fait ; entre rôles, qui la demande en répond. Le délégué rend
aussi le tour au rôle qui la lui a confiée. C'est lui qui la clôt, à son tour seulement ; s'il n'attend plus rien de la personne, il reprend le tour qu'il lui a donné (`turn`, son propre nom), ce qui s'écrit « la personne n'a pas répondu ici » ; si elle y a écrit depuis sans rendre le tour, il le lit d'abord, et cela se dit ; le résultat est à lire chez le responsable, qui peut la rouvrir. Close, elle dit à ce qui l'attendait si c'est par la
personne, un rôle ou un autre humain. La personne confie à un agent
ce qu'elle porte, le découpe, et porte une étape ; une étape qui en attend une autre ne lui est montrée qu'à son tour.
La personne en ouvre aussi une à deux d'emblée, depuis la page d'un groupe (`humans.hand`) : l'agent commence, et l'humain lit tout depuis l'ouverture. Aucune session ne le peut.

Un **récapitulatif par e-mail** (`yah/digest.py`, `yah/post.py`) suit les mêmes limites : une personne invitée n'y lit que ce que sa page lui montre.

D'un espace à l'autre, rien ne vaut accord, ne montre une conversation ou un écran, ni ne change un rôle ou un réglage.

## Groupes, acteurs, sessions

| Objet | Ce qu'il porte | Statuts |
|---|---|---|
| Groupe (un projet) | nom ; **brief**, stable (but, périmètre, dépôts, règles), écrit avec l'accord de la personne ; **en cours**, vivant (cap, priorités, décisions récentes), écrit par ses managers | actif · archivé |
| Équipe | nom, chef (un rôle, d'un autre groupe au besoin) ; rangée sous l'équipe où se trouve son chef | celui de son chef |
| Acteur : rôle | identifiant fixe, nom (qui peut changer), un seul groupe, une équipe (ou aucune : en tête), au besoin une seconde où il intervient, fiche, rang d'affichage | actif · archivé |
| Acteur : personne | nom | actif · archivé |
| Session | identifiant, rôle, conversation | active · arrêtée |

Quand un rôle entre dans un groupe qu'une autre personne lit, ou y est créé, yah l'écrit à la personne : quel rôle, par quelle session, et qui le lit désormais (`entered`, yah/tools/role.py).

- **Le chef se déclare sur l'équipe**, pas sur le rôle : le `manager` d'un rôle est le chef de son équipe. Donner un autre chef à une équipe y
  déplace tous ses rôles d'un geste ; l'ancien chef y reste. Placer un rôle sous un autre qui n'avait personne lui crée une équipe.
- **Intervenir dans une seconde équipe.** Le chef de la sienne tient sa fiche et sa façon de travailler ; celui de l'autre dit quoi y faire et dans
  quel ordre. Les deux, et ceux qui sont au-dessus d'eux, lisent et rangent ses tâches. Le rôle reçoit le brief des deux groupes. Il garde une
  seule place dans l'organigramme, et ce qui va « au manager » va au chef de la sienne.
- **Une équipe de métier** réunit des rôles de plusieurs missions (tous ceux qui livrent, par exemple). Sa règle est l'inverse : la mission dit quoi
  faire et quand, le chef du métier tient la façon de travailler ; un désaccord va à la personne. Il voit leurs fiches, leur état et le nombre de
  leurs tâches, jamais les tâches : ces missions ne se lisent pas entre elles. Cela se dit en créant l'équipe, et ne change plus.
- L'organigramme n'est pas un texte : il se déduit des équipes. Déplacer un rôle (groupe et
  équipe) est une seule écriture ; l'archiver aussi. Archiver ne supprime rien.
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
  soi-même, sauf à sa date. La personne n'a pas de files : ce qu'elle porte reste dans sa boîte jusqu'à sa réponse, sauf ce qui a son jour. Elle range une
  tâche jusqu'à un jour, ou l'agent le dit en lui donnant le tour : d'ici là, rien ne l'attend. Un message ou une autre échéance entre-temps se montre quand même.
- **Sa place à l'arrivée.** Au bout de la file. Une P1 ou une bloquante passe devant, mais derrière la demande en cours,
  celles auxquelles la personne tient (★) et les pressantes déjà en tête : elle n'interrompt rien.
- **Sa date.** Une demande porte une échéance (quand ce doit être fini) et des rappels (quand s'en occuper à nouveau).
  Rangée en « plus tard », elle est *datée* si elle a l'un ou l'autre : elle revient seule en tête de « maintenant », le
  jour de son premier rappel, vers 8 h, ou trois jours avant son échéance si elle n'a pas de rappel. Sans date, elle
  attend que quelqu'un y pense. Une session n'y range que ce qui attend une réponse, un événement ou une date imposée, et l'écrit
  (`waitingFor`) ; sans raison, l'outil refuse, et les anciennes sans raison sont montrées à part, à faire. Ce que la personne range elle-même
  n'en demande pas. Une P1 en « plus tard » sans date est à trancher : une date, ou P2.
- **Ce qu'elle attend.** Une demande en « plus tard » peut en attendre une autre, chez n'importe quel rôle, ou une question posée à la
  personne (`startsAfter`) : elle revient seule en « maintenant » dès que celle-là est close, faite ou abandonnée. Une date qu'elle porte la
  ramène aussi. L'outil `task` n'a qu'une question, `when` : `NOW` d'abord, le numéro de ce qu'elle attend, ou une date avec sa raison.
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
- **Une demande à toute une équipe.** Le chef la confie en un geste : une étape par rôle, et il dit combien avancent à la fois. Dès qu'une se clôt,
  faite ou abandonnée, la suivante démarre ; une étape rangée, ou qui attend un humain, n'occupe pas de place. Pas dans une équipe de métier, où
  la mission dit quoi faire.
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
- **La relance** (`yah/nudges.py`). Une session ouverte, au repos depuis 15 minutes avec du travail en « maintenant », reçoit un tour : reprendre,
  clore, ou écrire ce que la demande attend. Une fois par demande et par jour, trois rôles par minute, 54 tours par jour au plus. Jamais au
  travail, fermée, chez un rôle qui attend la personne ou une demande bloquante, ni pour une demande que ses étapes font avancer ailleurs. Elle
  ne vaut aucun accord. Coupée au départ : la personne l'allume d'une case sur `/reglages` (`nudges`) ; la pause de la remise la retient aussi.
- Aucun autre rappel ne lance un tour : ni à l'ouverture, ni à la reprise, ni après un résumé, ni
  pour les priorités de la personne. Une session au repos y reste tant que rien ne lui arrive. Après une ouverture, une
  reprise ou un résumé, la liste de ses tâches se joint au tour suivant, venu d'ailleurs.
- Le corps d'un fil n'entre jamais en silence : seule la ligne d'une info se joint à un tour, le reste passe par les tours que le mod soumet
  et par les résultats d'outils. C'est aussi la seule voie sur un compte Claude dont
  un plugin écarte les crochets qui ajoutent du texte au contexte.
