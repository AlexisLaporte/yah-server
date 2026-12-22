# Les pages de yah

Elles sont pour la personne, dans son navigateur. L'entrée de l'installation la reconnaît (`docs/installer.md`) :
Cloudflare Access, par son adresse et `YAH_PEOPLE` (`adresse=Nom,…` ; sans lui, 403 pour tous), ou son mot de passe. Un
POST n'est admis que si son `Origin` est `YAH_ORIGIN`. L'API reste fermée à une personne : elle exige un jeton de machine.

## Les textes : `/edit`

La page liste les textes en vigueur ; chacun s'ouvre dans un formulaire et
s'enregistre comme une nouvelle version, sous les mêmes règles qu'une session (version en vigueur,
aucun secret) : briefs, en cours et fiches des rôles actifs. La personne est manager de tous les groupes,
même d'un groupe qui n'en a pas encore. On y arrive depuis la page d'un projet ou d'un rôle, ou par la recherche.
Ses versions sont signées `navigateur` et son nom.

**La recherche** du haut de chaque page y mène aussi (`?q=`). Elle rend d'abord les tâches ouvertes : par leurs mots, ceux
de leurs messages, le nom d'un rôle, ou la fin de leur numéro (« 714 », « atelier ui 714 ») ; puis les textes. Un lien reprend
la même recherche dans l'historique, pour ce qui est clos.

## La boîte : `/boite`

Les demandes que porte la
personne, les bloquantes d'abord, puis les fils qu'elle n'a pas lus, et la pause. Chaque fil s'ouvre avec tous ses
messages. À une demande, elle répond d'une option ou d'un texte libre, qui la clôt ; elle demande une précision, qui
la laisse ouverte ; ou elle la ferme sans répondre (abandonnée). Une nouvelle se marque lue, une par une ou toutes à la
fois, jusqu'au dernier message que la page montrait. Un geste fait ici porte le canal `page`.

## L'accueil : `/equipe`

L'adresse nue y mène. La page rend `GET /team` (`yah/team.py`) avec
les noms, signes et couleurs du lexique (`docs/lexique.md`), et dans son ordre :
- en tête, le compte des sessions ouvertes, de celles au travail, de ce qui attend la personne et des machines ;
- puis les fils qui l'attendent, chacun menant à sa page dans la boîte ;
- puis chaque projet actif : ses rôles, l'état du plus pressant, ce qui attend la personne ;
- puis les sessions ouvertes sous un rôle ou un projet que yah ne tient pas ;
- enfin, les sessions sans rôle et l'état des machines.

## Tâches

`/taches` : toutes les demandes ouvertes que portent les rôles, dans une matrice. En lignes, la priorité (sans priorité, une demande compte
en P3) ; en colonnes, à faire maintenant, datée, plus tard. Une case s'ouvre dessous en liste (`case`, dans l'adresse) ; deux autres
listes donnent ce qui remonte dans le centre des sessions, et ce qui attend quelqu'un d'extérieur. Ce que porte la personne est dans sa
boîte. La page d'un projet montre la même matrice, pour ses seules demandes.

Sur la page d'une demande que porte un rôle, elle dit quand la faire : Now, Daté ou Plus tard, les rappels, l'échéance, la priorité, en un
enregistrement. « Plus tard » retire les dates ; une date donnée à une demande « plus tard » la rend datée.

## Historique

`/historique` : tout ce que les sessions ont reçu et traité, messages et tâches ensemble, jour par jour, 50 par page. La personne y
lit tout. La page s'ouvre sur ce qui s'est passé entre les rôles, ce qu'elle n'a pas déjà vu passer ; ailleurs, ce qui passe par
elle, ce qu'un rôle s'est donné, ou tout. Elle se filtre par projet et par état, et se cherche par mots, comme `GET /history`. Une
ligne donne le sujet, ce qui s'en retient, qui, combien de temps et le numéro ; dépliée, l'échange. Les nombres sont ceux du jour.
Tout est dans l'adresse (`q`, `voir`, `projet`, `role`, `etat`, `avant`) : les pages d'un projet et d'un rôle y mènent, déjà filtrée.

## Projets et rôles

Chaque écriture passe par celles de `PUT /actors` et `PUT /projects` (version montrée, cycles, refus),
signée `navigateur` / `Nom`. Elle vaut aussi pour un groupe réservé à une machine, comme ses textes.

| Page | Ce qu'on y fait |
|---|---|
| `/projet/{g}` (`_` : rôles transverses) | ses rôles en arbre (état, depuis quand, machine, demande en cours et comptes, voir, rejoindre ou reprendre) ; toutes ses demandes ouvertes, dans la matrice des tâches, et les 15 dernières closes ; brief, en cours, derniers changements ; changer son dossier de travail |
| `/demande/{n}` | un échange en entier, et quand le faire. La personne lit tout, même entre deux rôles ; elle n'écrit que là où elle prend part |
| `/ecran/{sid}` | la copie de l'écran d'une session ouverte |
| `/projet/{g}/archiver` | archiver le projet **et ses rôles** en une transaction ; refusé tant qu'une session d'un de ses rôles est ouverte ou qu'un rôle d'un autre projet est sous l'un d'eux. Le oui ne vaut que pour l'état montré (412 sinon) |
| `/projet/{g}`, archivé | le rouvrir avec les rôles choisis ; ceux archivés du même geste sont cochés |
| `/projet/{g}/role`, `/projets/nouveau` | créer un rôle, un projet |
| `/role/{r}` | session, vues (nouvelles, maintenant, plus tard, j'attends, dernières clôtures), fiche ; changer son projet et son manager, l'archiver, le rouvrir |
| `/archives` | les projets archivés, et les rôles archivés des projets actifs |
| `/modeles` | les modèles de rôle, en entier |

Archiver un rôle, d'ici ou par `PUT /actors`, abandonne les demandes ouvertes qu'il porte (« projet archivé », « rôle
archivé ») : leurs auteurs le lisent dans leurs nouvelles. Ce qu'il attendait des autres reste ouvert.

**Style.** Un dessin à plat, un seul accent, le clair et le sombre selon `prefers-color-scheme`. La page
reste lisible sur téléphone, sans aucun script. Chaque page porte, dans « Boîte », le nombre de fils qui
attendent la personne.

## Application installable et notifications

yah est une PWA : chaque page déclare un manifeste
(`/manifest.webmanifest`, ouverture sur `/equipe`) et ses icônes. Elle charge aussi le seul script de yah,
`/push.js`, que la politique de sécurité admet (`script-src 'self'`, aucun script en ligne). Ce script
enregistre le service worker `/sw.js`. Sur `/boite`, il montre en plus « Notifications sur cet appareil » :
activer, envoyer un essai, couper. Ces fichiers sont derrière l'entrée, comme le reste de yah.

- **Ce qui est notifié.** Quand une demande arrive à la personne (ouverte, passée par un rôle ou rouverte),
  `yah/push.py` la pousse à chaque appareil inscrit (table `push_subscriptions`), hors pause. Le titre dit si
  elle bloque et de qui elle vient, le corps son sujet ; un toucher l'ouvre dans la boîte. Les nouvelles, les
  messages suivants et ce qu'elle a tapé elle-même ne sont pas notifiés.
- **Envoi.** L'envoi part après la réponse au geste, sans la retenir. Un appareil que son service de
  notification dit disparu (404, 410) est oublié ; une autre erreur est notée sur l'inscription.
- **Inscription.** `POST /push/subscriptions` reçoit ce que rend `PushSubscription.toJSON()`, plus un
  libellé. `POST /push/subscriptions/remove` et `POST /push/test` prennent `{"endpoint": …}`. Ce sont des
  gestes de la personne : mêmes règles que `/boite`.
- **La clé de notification.** `YAH_VAPID_PRIVATE_KEY` est la clé privée P-256 :
  32 octets en base64url. Sans elle,
  rien ne part, l'inscription répond 503 et la page le dit. La changer oblige chaque appareil à se réinscrire.
- **Réseau.** Le service doit joindre en HTTPS les services de notification des navigateurs (Google,
  Mozilla, Apple).
- **iPhone.** Les notifications n'y arrivent que si yah est ajouté à l'écran d'accueil (iOS 16.4 ou plus
  récent), puis ouvert de là.
