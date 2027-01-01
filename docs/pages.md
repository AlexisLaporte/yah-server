# Les pages de yah

Elles sont pour la personne, dans son navigateur. L'entrée de l'installation la reconnaît (`docs/installer.md`) :
Cloudflare Access, par son adresse et `YAH_PEOPLE` (`adresse=Nom,…` ; sans lui, 403 pour tous), ou son mot de passe. Un
POST n'est admis que si son `Origin` est `YAH_ORIGIN`. L'API des machines lui reste fermée : elle exige un jeton.

## Les textes : `/edit`

La page liste les textes en vigueur ; chacun s'ouvre dans un formulaire et
s'enregistre comme une nouvelle version, sous les mêmes règles qu'une session (version en vigueur,
aucun secret) : briefs, en cours et fiches des rôles actifs. La personne est manager de tous les groupes,
même d'un groupe qui n'en a pas encore. On y arrive depuis la page d'un projet ou d'un rôle, ou par la recherche.
Ses versions sont signées `navigateur` et son nom.

**La recherche** du haut de chaque page y mène aussi (`?q=`). Elle rend d'abord les tâches ouvertes : par leurs mots, ceux
de leurs messages, le nom d'un rôle, ou la fin de leur numéro (« 714 », « atelier ui 714 ») ; puis les textes. Un lien reprend
la même recherche dans l'historique, pour ce qui est clos.

## Répondre à une demande : `/boite/{n}`

Une demande que porte la personne, ou un fil qu'elle n'a pas lu, avec tous ses messages ; la liste est « Pour moi », où mène l'ancienne
adresse `/boite`. Elle répond d'une option ou d'un texte libre, qui la clôt ; elle demande une précision, qui la laisse ouverte ; ou elle la
ferme sans répondre (abandonnée). Une tâche a d'abord « C'est fait ». Un message se marque lu, un par un ici, ou tous à la fois sur « Pour moi », jusqu'au dernier message
que la page montrait. Un geste fait ici porte le canal `page` et ramène à « Pour moi », qui le confirme.

## Une adresse inconnue

Dans un navigateur, une page qui le dit et ramène à « Pour moi » ; à une machine, le JSON habituel.

## Le site : `site/`

Une application React (TypeScript, Vite, Tailwind), construite dans `yah/static/app` et commitée : installer yah ne demande pas
Node. Elle tient l'accueil, la page d'un rôle, sa conversation, l'écran et les choses à faire ; les autres pages sont encore rendues par `yah/ui*.py`, et y passent une par une.
Dans `site/` : `pnpm install`, puis `pnpm types` (les types, tirés de `yah/routes/site.py`), `pnpm check`, `pnpm test`,
`pnpm build`. La CI refait tout et refuse un écart ; en cas de conflit sur un fichier construit, on reconstruit.

Elle ne parle qu'à `/api/…`, que seule la personne peut appeler (sauf `/api/todos`, ouvert aussi aux membres). `/api/live` lui dit que quelque chose a changé, sans le contenu : elle
relit alors ce qu'elle montre. Le texte d'une session s'affiche tel quel, jamais comme du HTML.

## Un agent : `/conversation/{rôle}`, `/equipe/{rôle}`, `/role/{rôle}`

Trois onglets : sa conversation, ses tâches, sa fiche. Un agent ouvert s'ouvre sur sa conversation, un agent fermé sur ses tâches.

`/equipe/{rôle}`, ses tâches : ses questions à la personne, avec leurs réponses proposées ; celle où il s'est arrêté, avec de quoi le relancer ;
en cours, à faire, plus tard ; ce qu'il attend, ce qu'il n'a pas lu, ce qu'il a fini ; un champ pour lui écrire, qui lui ouvre une demande ; et
son équipe. Pour écrire sur une de ses tâches, on l'ouvre.

## La conversation : `/conversation/{rôle}`

Les derniers échanges de la session d'un rôle, ses questions à la personne, et le même champ pour lui écrire. Les échanges viennent de la
machine de la session, tant que la page est ouverte et si le réglage de cette machine le permet ; yah n'en garde rien.

## Tâches

`/taches` : toutes les demandes ouvertes que portent les rôles, dans une matrice. En lignes, la priorité (sans priorité, une demande compte
en P3) ; en colonnes, à faire maintenant, datée, plus tard. Une case s'ouvre dessous en liste (`case`, dans l'adresse) ; deux autres
listes donnent ce qui remonte dans le centre des sessions, et ce qui attend quelqu'un d'extérieur. Ce que porte la personne est dans
« Pour moi ».

Sur la page d'une demande que porte un rôle, elle dit quand la faire : maintenant, à une date ou plus tard, les rappels, l'échéance, et si elle est urgente (P1), en un
enregistrement. Décochée, une demande que son agent avait mise en P2 ou P3 y reste. Le texte vient d'abord ; ces réglages sont à côté, ou dessous sur un
téléphone. Si son agent s'est arrêté dessus, la page le dit et propose de le relancer. « Plus tard » retire les dates ; une date donnée à une demande « plus tard » la rend datée.

## Groupes : `/equipe` et `/projet/{groupe}`

`/equipe` : une carte par groupe, avec ce que son brief dit d'abord, ce qui attend la personne, les agents sans activité et le nombre de tâches ;
`?vue=agents` montre tous les agents, leur état et leur organigramme, puis les machines.

La page d'un groupe s'ouvre sur ses tâches, rangées par ce qu'elles deviennent ; la personne y donne une tâche à un de ses agents (`POST
/projet/{groupe}/tache`) et relance un agent arrêté. Deux autres vues : son équipe, et son but avec ses règles et sa gestion (`?voir=equipe`, `?voir=but`).
Sans script : les trois sont dans la page.

## Pour moi : `/a-faire`

La page d'arrivée (`yah/awaiting.py`), en trois parties comptées à part :
- **À décider** : les questions des agents, avec leurs réponses ; celles ouvertes à l'écran d'une session.
- **À faire** : ce que les agents lui confient, seule ou à deux, c'est-à-dire toute demande à deux, ou sans réponses proposées ; puis ses autres tâches, les plus en
  retard d'abord. « C'est fait » la clôt sans un mot (`POST /api/demands/{n}/done`) et s'annule (`/undo`) ; « Répondre » rend une tâche à deux à l'agent, et clôt l'autre.
- **Messages** : ce qui est à lire, et à la demande ce qui l'a été (`GET /api/news/earlier`).

Puis, sans couleur d'alerte, les tâches de ses agents sans activité, que la personne peut relancer (`POST /api/demands/{n}/resume`), et ce qu'elle attend. La pastille du menu est la
somme des deux premières parties.

C'est la seule page ouverte à un **membre** (`YAH_MEMBERS`, `adresse=Nom,…`, avec Cloudflare Access) ; toutes les autres le refusent, et un essai les
passe une par une. Chacun ne voit que ce qu'il a écrit ou ce qui lui est confié : une chose à soi reste à soi, même pour la personne à qui les sessions
appartiennent.

Un membre peut demander quelque chose à une session. La demande attend chez cette personne, qui l'envoie (dans ses mots, à la session qu'elle
choisit), la prend pour elle ou la refuse. Le membre voit qu'une session y travaille ou a répondu ; jamais laquelle, ni sa réponse.

Ces choses vivent dans leurs propres tables (`yah/todos.py`), qu'aucune machine ni aucun agent ne lit. Leur API, `/api/todos`, n'admet que les
personnes, et une écriture ne vient que d'une page de yah.

## Les réglages : `/reglages`

Les règles que la personne choisit, pour toutes les machines, sans livraison : les jours avant l'échéance, l'heure des rappels, la couleur d'une
P1 et d'une P2, ce qui est toujours rouge, quand une session est dite au repos, quand l'écran en direct s'arrête. Chaque
enregistrement est une version signée ; la page montre les dix dernières et ce qu'elles ont changé. Ce qui ouvre une machine (montrer
son écran, ses conversations) n'y est pas : la machine seule le règle, dans `~/.config/yah/local.json`.

## Activité

`/historique` : tout ce que les agents et la personne ont fini, répondu ou écrit, jour par jour, 50 par page. La page s'ouvre sur
tout ; ailleurs, ce qui s'est passé entre agents, ce qui passe par elle, ou ce qu'un agent s'est donné. Elle se filtre par groupe et par
état, et se cherche par mots, comme `GET /history`. Une ligne dit qui a fait quoi, ce qui s'en retient, dans quel groupe, à la demande de
qui et en combien de temps ; dépliée, l'échange. Les nombres sont ceux du jour.
Tout est dans l'adresse (`q`, `voir`, `projet`, `role`, `etat`, `avant`) : les pages d'un projet et d'un rôle y mènent, déjà filtrée.

## Projets et rôles

Chaque écriture passe par celles de `PUT /actors` et `PUT /projects` (version montrée, cycles, refus),
signée `navigateur` / `Nom`. Elle vaut aussi pour un groupe réservé à une machine, comme ses textes.

| Page | Ce qu'on y fait |
|---|---|
| `/projet/{g}` (`_` : rôles transverses) | ses rôles en arbre (état, depuis quand, machine, demande en cours et comptes, voir, rejoindre ou reprendre) ; toutes ses demandes ouvertes, par ce qu'elles deviennent, et les 15 dernières closes ; brief, en cours, derniers changements ; changer son dossier de travail |
| `/demande/{n}` | un échange en entier, et quand le faire. La personne lit tout, même entre deux rôles, et écrit au porteur de toute demande ouverte ; un bouton ouvre la session de ce porteur dans Claude |
| `/ecran/{sid}` | l'écran d'une session ouverte, en direct et en lecture seule ; il s'arrête quand la page passe à l'arrière-plan, et après 30 minutes |
| `/projet/{g}/archiver` | archiver le projet **et ses rôles** en une transaction ; refusé tant qu'une session d'un de ses rôles est ouverte ou qu'un rôle d'un autre projet est sous l'un d'eux. Le oui ne vaut que pour l'état montré (412 sinon) |
| `/projet/{g}`, archivé | le rouvrir avec les rôles choisis ; ceux archivés du même geste sont cochés |
| `/projet/{g}/role`, `/projets/nouveau` | créer un rôle, un projet |
| `/role/{r}` | fiche, session ; son équipe, et placer ou créer un rôle sous lui ; changer son projet et son manager, le renommer (avec les textes qui citent encore un ancien nom), l'archiver, le rouvrir |
| `/archives` | les projets archivés, et les rôles archivés des projets actifs |
| `/modeles` | les modèles de rôle, en entier |

Archiver un rôle, d'ici ou par `PUT /actors`, abandonne les demandes ouvertes qu'il porte (« projet archivé », « rôle
archivé ») : leurs auteurs le lisent dans leurs nouvelles. Ce qu'il attendait des autres reste ouvert.

**Style.** Un dessin à plat, un seul accent, le clair et le sombre selon `prefers-color-scheme`. La page
reste lisible sur téléphone ; celles de `yah/ui*.py` se passent de tout script. Chaque page porte, dans « Boîte », le nombre de fils qui
attendent la personne.

## Application installable et notifications

yah est une PWA : chaque page déclare un manifeste
(`/manifest.webmanifest`, ouverture sur `/a-faire`) et ses icônes. Celles de `yah/ui*.py` ne chargent qu'un script,
`/push.js`, que la politique de sécurité admet (`script-src 'self'`, aucun script en ligne). Ce script
enregistre le service worker `/sw.js`. Sur `/reglages`, il montre en plus « Notifications sur cet appareil » :
activer, envoyer un essai, couper. Ces fichiers sont derrière l'entrée, comme le reste de yah.

- **Ce qui est notifié.** Quand une demande arrive à la personne (ouverte, passée par un rôle ou rouverte),
  `yah/push.py` la pousse à chaque appareil inscrit (table `push_subscriptions`), hors pause. Le titre dit si
  elle bloque et de qui elle vient, le corps son sujet ; un toucher ouvre la demande. Les nouvelles, les
  messages suivants et ce qu'elle a tapé elle-même ne sont pas notifiés.
- **Envoi.** L'envoi part après la réponse au geste, sans la retenir. Un appareil que son service de
  notification dit disparu (404, 410) est oublié ; une autre erreur est notée sur l'inscription.
- **Inscription.** `POST /push/subscriptions` reçoit ce que rend `PushSubscription.toJSON()`, plus un
  libellé. `POST /push/subscriptions/remove` et `POST /push/test` prennent `{"endpoint": …}`. Ce sont des
  gestes de la personne : mêmes règles que `/boite/{n}`.
- **La clé de notification.** `YAH_VAPID_PRIVATE_KEY` est la clé privée P-256 :
  32 octets en base64url. Sans elle,
  rien ne part, l'inscription répond 503 et la page le dit. La changer oblige chaque appareil à se réinscrire.
- **Réseau.** Le service doit joindre en HTTPS les services de notification des navigateurs (Google,
  Mozilla, Apple).
- **iPhone.** Les notifications n'y arrivent que si yah est ajouté à l'écran d'accueil (iOS 16.4 ou plus
  récent), puis ouvert de là.

## Inviter une personne dans un groupe

Les écrans (`yah/ui_invite.py`, `static/invitation.js`) : la vue « Équipe » d'un groupe montre ses personnes et le champ pour inviter ; le lien n'est montré qu'une fois.
Il porte son secret après le « # » : le script le lit, le retire de l'adresse et l'envoie par `POST /invitation`. Un lien fini, annulé, déjà servi ou ouvert par un autre
compte a la même phrase. Une personne sans espace à elle n'a pas de menu : ses groupes et son compte seulement, et droit dans son groupe si elle n'en a qu'un.
