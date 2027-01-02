# L'API de yah

Tout est en JSON ; les dates sont en millisecondes depuis l'époque. « La personne » est celle à qui appartiennent les
machines ; les autres notions sont dans `docs/lexique.md`.

## Identité

Un jeton par machine (`Authorization: Bearer …`), et un par agent, qui n'ouvre que `/mcp` ; yah n'en garde que le sha256. Chaque écriture porte aussi
`Yah-Session` (identifiant complet de la session) et, si la session en a un, `Yah-Role`, **encodé en pourcent (UTF-8)**
comme dans les URL (« atelier%20donn%C3%A9es ») : un en-tête ne porte que de l'ASCII ; yah le décode avant tout contrôle.
La machine vient toujours du jeton, jamais du corps. Un `Yah-Session` que publie une autre machine (les identifiants sont
publics, `GET /sessions`) : **403**.

**Derrière Cloudflare Access** (l'une des deux entrées, `docs/installer.md`), yah vérifie lui-même, sur chaque route sauf
`/health`, l'assertion `Cf-Access-Jwt-Assertion` : signature par les clés publiques de l'équipe, émetteur, audience,
expiration (401). Une autre zone Cloudflare qui viserait le même serveur ne passe donc pas. Le client envoie
`CF-Access-Client-Id` et `CF-Access-Client-Secret`.

**Les clés de machine** (`yah/keys.py` ; la page d'approbation et le programme de la machine restent à faire, le jeton durable reste donc en
service). La machine crée une clé Ed25519 et la garde. `POST /machines/enrol` `{machine, publicKey}` rend `{code, fingerprint, expiresIn, audience}` : le
code vaut dix minutes et une fois, et la personne le tape sur le site, qui lui montre l'empreinte. Ensuite `POST /machines/token` `{assertion}` rend
`{token, expiresIn}`, un jeton d'une heure au plus. `assertion` est un JWT EdDSA d'une minute au plus : `iss` l'empreinte, `aud` l'`audience`, `iat`,
`exp`, et `jti` (16 à 64 caractères) qui ne sert qu'une fois. Un jeton neuf met fin au précédent en quatre minutes. Un refus d'identité est toujours
**401** ; **403** : machine muette depuis trente jours, ou réseau qui n'est pas le sien ; **429** : trop d'essais.

**Ce que cela garantit, et pas plus.** Un jeton vaut pour une machine de la personne, pas pour un tiers. Le rôle et la
session sont déclarés par le client : yah ne protège pas contre une session malveillante de la même machine, il rend
l'auteur de chaque version connu. En particulier, n'importe quelle machine peut changer l'organigramme d'un groupe non
réservé, donc ses managers : c'est admis, et `GET /actors/{rôle}/history` dit qui a écrit chaque version.

**Un centre des sessions** (yah-control-center) écrit sans rôle ni session, avec `Yah-Surface: centre` : admis pour
`PUT /actors/{rôle}` seulement (403 ailleurs), dans tout groupe que cette machine a le droit d'écrire. L'historique dit
« centre » et le nom de la machine, jamais le nom de la personne : toute session de la machine peut lire son jeton, il
n'atteste donc pas la personne. Seule l'entrée de yah l'atteste, sur ses pages.

## Rôles (acteurs)

| Appel | Effet |
|---|---|
| `GET /actors?since=<seq>&status=active\|archived` | `{seq, actors: [...]}` : les acteurs changés depuis `seq`, actifs et archivés sans `status` ; **304** si rien n'a changé. Un filtre `status` sert une lecture, pas un suivi : un rôle qui quitte ce statut n'y est pas rendu |
| `GET /actors/{rôle}` (+ `/history`) | un acteur, avec `ETag: "<version>"` ; ses versions, la plus récente d'abord |
| `PUT /actors/{rôle}` `{"group", "manager", "status", "after"?, "name"?}` | crée le rôle ou le change d'un coup : déplacer, ranger, archiver, rouvrir, renommer (`name`). L'état s'écrit en entier (422 s'il manque un champ, sauf `after` et `name`) ; rend l'acteur |
| `GET`, `PUT /actors/{rôle}/card` `{"body"}` | sa fiche, versionnée ; 404 sans fiche |

Un acteur : `{kind, name, formerNames, group, manager, rank, status, manages, version, card, seq, author, at}`. `kind`
vaut `role` ou `person` (la personne, `personne`, que rien n'écrit) ; `group` est `null` pour un rôle
transverse ; `card` est la version de sa fiche, `null` sans fiche ; `author` porte `machine`, `role`,
`session` et `surface` ; `formerNames`, ses anciens noms, du plus ancien au plus récent (`[]` s'il n'en a pas).

- **Renommer** (`name`) : le nom n'est pas l'identifiant du rôle, que yah garde pour lui. Ses fils, sa fiche, son
  historique, sa place et ses sessions le suivent. **En entrée, un ancien nom vaut partout le nom actuel** : dans un
  chemin, `Yah-Role`, un destinataire, un manager, le `role` d'une session publiée. **En sortie, yah ne rend que le nom
  actuel**, sauf dans les textes, dont il ne réécrit que le titre de la fiche (sa première ligne, si c'est l'ancien nom seul), et dans la signature de ce qui était écrit (`author.role`). Le rôle prend une
  nouvelle version ; sa fiche aussi ; ses fils, les rôles sous lui et les listes de sessions, un nouveau `seq`. 409 : un
  nom qu'un autre rôle porte ou a porté, ou une session ouverte sous un rôle dont le mod, d'avant 0.91.0, ne suivrait pas ; 422 : un rôle archivé. Il peut reprendre un de ses anciens noms.
- **Écrire** exige `If-Match: "<version>"`, ou `If-None-Match: *` pour créer : 412 si une autre a écrit
  entre-temps, 428 sans l'un ni l'autre. Toujours sous un `Yah-Role` (400 sinon), sauf le centre. Les
  mêmes règles valent pour tous les textes ci-dessous.
- `longName` : le nom long d'un rôle, pour l'affichage seulement (80 caractères, ou `null`) ; il ne désigne jamais le rôle. Il se pose par l'outil `role` (`move`, `long_name`), ou par la personne sur la fiche de l'agent (`/role/{nom}`).
- **Équipes** : `manager` est le chef de l'équipe `team` du rôle ; `leads`, l'équipe qu'il dirige ; `helps`, celle où il intervient en plus de la
  sienne, `{team, lead, group, craft}` (`craft` : une équipe de métier) ou `null`. En écriture, `manager` nomme un chef, et `helps` une équipe (absent : ne change pas ; `null` : aucune).
  Créer une équipe, la renommer ou lui donner un autre chef : l'outil `role` (`equipe`) et la page d'un rôle.
- **Manager** (`manages`) : un rôle qui a des rôles actifs sous lui, ou qui n'a pas de manager. Rien ne
  l'écrit. Quand il change par ricochet, l'acteur prend un nouveau `seq`, pas une nouvelle version.
- **Refus.** 422 : groupe ou manager inconnu ou archivé, cycle de managers, `after` hors du groupe.
  409 : archiver un rôle qui a des rôles actifs sous lui ou une session ouverte.
- **Rang.** `after` nomme le rôle qui précède dans le groupe, `null` pour la première place ; absent, la
  place ne change pas, et un rôle qui arrive va à la fin. yah calcule `rank`, non dense, et renumérote
  le groupe quand la place manque : les autres rôles prennent un nouveau `seq`, pas une nouvelle version.
- **Archiver ne supprime rien** : le rôle et sa fiche se relisent, et il se rouvre par la même route. Une
  fiche archivée ne s'écrit pas (409).
- Déplacer un rôle emmène sa fiche. Les versions d'une fiche se suivent d'un groupe à l'autre.
- Un nom, actuel ou ancien, ne désigne qu'un rôle dans tout yah (comparé en minuscules, NFC). Sa phrase est la ligne « Rôle : … » de sa fiche.

## Groupes (projets)

| Appel | Effet |
|---|---|
| `GET /projects?since=<seq>` | `{seq, projects: [...]}` : `{name, status, folder, color, version, brief, current, seq, author, at}` ; `brief` et `current` sont les versions des deux textes, `null` sans texte ; 304 si rien n'a changé |
| `GET /projects/{g}` (+ `/history`) | un groupe, avec son `ETag` ; ses versions |
| `PUT /projects/{g}` `{"status", "folder"}` | crée, archive ou rouvre un groupe, ou change son dossier de travail ; 409 pour archiver un groupe qui a des rôles actifs |
| `PUT /projects/{g}/color` `{"color"}` | la couleur du nom du groupe, ou `null` ; `turquoise`, `violet`, `rose`, `sable`, `olive`, `bleu`, `vert`, `orange`, `rouge`, sinon 422. Par un rôle, ou par le centre des sessions (`Yah-Surface: centre`) ; sans version : le dernier choix gagne |
| `GET`, `PUT /projects/{g}/brief` et `/projects/{g}/current` `{"body"}` | les deux textes, versionnés ; 404 sans texte, 409 pour écrire dans un groupe archivé |

- **Brief** : le but, le périmètre, les dépôts, les règles. **En cours** : le cap et les priorités, écrit
  par un manager du groupe seulement (403 sinon), c'est-à-dire un de ses rôles qui est manager, ou un
  rôle d'un autre groupe qui a un des siens sous lui.
- **Dossier de travail** (`folder`, ou `null`) : un chemin sous `YAH_WORKSPACE_ROOT` (le même arbre sur chaque machine),
  six niveaux au plus, segments `[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}` : ni dossier caché, ni « .. », ni
  domicile ou système (422). Une fois le groupe créé, seul un manager le change. Le mod en déduit
  `<dossier>/.claude/session.json` (`{"group": "<g>"}`), écrit s'il manque. Le brief ne le déclare pas (422).
- Un texte fait 256 Kio au plus et, en caractères : brief 16 000, en cours 8 000, fiche de rôle 8 000 (422).
- **`POST /batch`** `{"writes": [{"group", "kind", "name"?, "body", "version"}]}` écrit plusieurs textes en une
  transaction : tous passent ou aucun. `kind` vaut `brief`, `current` ou `role` (avec `name`), `version` est
  celle sur laquelle chaque écriture s'appuie (0 : texte neuf). Refusé, le lot répond le code de la
  première écriture refusée, avec son rang ; 200 écritures et 8 Mio au plus.

`CLAUDE.md` et `.mcp.json` ne passent pas par yah : ce sont les fichiers de Claude Code sur chaque
machine, et le mod n'y touche pas.

## Textes

`GET /texts?since=<seq>` : `{seq, more, texts}`, la version en vigueur de chaque texte changé depuis `seq`, par pages ;
304 si rien n'a changé. Chaque machine en tient une copie, d'où ses sessions lisent leurs consignes sans réseau.
Un texte est `{kind, version, seq, author, at, body}`, avec `group` pour un `brief` ou un `current` (l'en cours), `role`
pour une `card` (la fiche). Rien d'autre : qui est actif, sous qui, et dans quel dossier se lit dans `/actors` et
`/projects`. Un rôle archivé garde sa dernière fiche.

## Historique

`GET /history` : ce qui a été reçu et traité, les demandes closes (à l'heure de leur clôture) et les infos (à celle de leur
envoi), du plus récent au plus ancien. Une session y trouve ce à quoi **son rôle, ou un rôle sous lui**, a pris part ; sans
rôle, rien. Ce qui est encore ouvert se lit dans les vues d'un acteur. Rend `{threads, next}` : des en-têtes de fils, chacun
avec `result` (le texte de la clôture, ou celui de l'info, 400 caractères au plus), et le repère de la page suivante, `null` à la fin.

| Paramètre | Effet |
|---|---|
| `q` | des mots (200 caractères, 10 mots au plus) : tous doivent être dans le sujet, un message ou le nom d'un rôle du fil. Sans accent, sans casse, au singulier comme au pluriel ; « le », « de » ne comptent pas. Un nombre est aussi la fin d'un numéro de fil (`852`) ou le numéro entier d'un message |
| `family` | `roles` (entre les rôles), `person` (avec la personne), `self` (ce qu'un rôle s'est donné) |
| `group` | un projet (`_` : les rôles transverses) : celui de qui fait le travail ou reçoit l'info ; adressé à la personne, celui de l'auteur |
| `actor` | un participant |
| `status` | `faite` ou `abandonnee` |
| `since`, `until` | des millisecondes : de l'un, compris, à l'autre, exclu |
| `limit`, `before` | 20 par page, 100 au plus ; `before` est le `next` de la page d'avant |

## Fils

Un seul objet pour ce que les rôles s'écrivent, ce qu'ils demandent à la personne et ce
qu'ils ont à faire. Un fil est une **info** ou une **demande** ; il a un auteur, un destinataire, un sujet, et ses
messages dans l'ordre. Une demande a en plus un **porteur** et un statut. Une tâche est une demande à soi.

| Appel | Effet |
|---|---|
| `POST /threads` | ouvre un fil (corps ci-dessous) ; 201 |
| `GET /threads?since=<seq>` | `{seq, more, threads}` : les en-têtes des fils changés depuis `seq` ; 304 si rien. `since=0` : ce qui vit encore (demandes ouvertes, fils non lus) |
| `GET /threads?ids=<a,b>` | jusqu'à 50 fils avec leurs messages, ceux que l'appelant peut lire |
| `GET /threads/{id}` | un fil et ses messages, avec son `ETag` ; 404 pour qui n'a pas à le lire |
| `GET /actors/{nom}/views` | `{news, now, later, waiting}` : les en-têtes des quatre vues d'un acteur |
| `POST /threads/{id}/messages` `{"text"?, "choice"?, "upTo"?, "to"?}` | ajoute un message ; `to`, avec `YAH_DELEGATES` : les noms de ceux à qui il s'adresse, parmi ceux qui suivent la demande : eux seuls l'ont à lire, rien n'est caché aux autres ; `choice`, le rang d'une option, est la réponse du porteur : la demande est faite |
| `PATCH /threads/{id}` `{"queue", "after", "priority", "blocking", "due", "reminders", "ref", "owner", "assignee", "starred", "partOf", "startsAfter"}` | range, ordonne, passe à un autre, pose l'étoile, ou range dans un ensemble ; sur `If-Match` |
| `POST /threads/{id}/hand-over` `{"upTo", "text"?}` | la personne (bandeau) rend une tâche qu'elle porte, à deux ou confiée à elle seule, à son agent : il la porte seul et la clôt. 409 pour une question |
| `POST /threads/{id}/put-off` `{"upTo", "until"}` | la personne (bandeau) range ce qu'elle porte jusqu'à ce jour, demain au plus tôt : `reminders` et `returnsOn` le disent, et d'ici là la demande n'attend plus rien d'elle |
| `POST /threads/{id}/close` `{"status": "faite"\|"abandonnee", "result", "upTo"?, "isFinal"?}` | clôt, avec son résultat ou sa raison ; à deux, la réponse de la personne rend le tour à l'agent, sauf `isFinal` ; sur `If-Match` |
| `POST /threads/{id}/reopen` `{"text"}` | rouvre une demande close, avec la raison ; elle revient en « maintenant » chez son porteur |
| `POST /threads/{id}/read` `{"upTo"}` | l'accusé : lu jusqu'à ce message |

**Numéros.** Un fil porte le numéro de son premier message, et `{id}` est celui d'un fil ou de l'un de ses
messages. `task` est l'ancien numéro d'une tâche convertie, `null` ailleurs.

**Ouvrir** : `{"kind", "to", "subject", "text"?, "priority"?, "blocking"?, "due"?, "reminders"?, "ref"?, "owner"?, "options"?,
"about"?, "queue"?, "after"?, "partOf"?, "startsAfter"?, "isProgramme"?}`. Une info n'a que `to`, `subject` et `text`.
- `to` : `{"actor": <nom>}`, `{"group": <g>}` ou `{"all": true}` (une info seulement). Une demande à un groupe va à
  son manager : le premier de ses rôles de tête, par rang, qui est manager, sinon le manager de cette tête. Une info à
  plusieurs va à chacun des acteurs actifs à cet instant ; seul son auteur y ajoute un message.
- `subject` : une ligne de 120 caractères au plus, lisible par toute machine. `text` : obligatoire, sauf à soi.
- `waitingFor` : ce qu'attend une demande en « plus tard » (`null` ailleurs) ; écrit par l'outil `task`, pas par ces routes.
- `priority` : `P1` à `P3`. `due` : `AAAA-MM-JJ`. `ref` : une URL `https://`, vers une source qui n'est pas recopiée.
- `reminders` : jusqu'à 10 dates `AAAA-MM-JJ`, rendues triées et sans doublon ; `[]` les retire. À l'ouverture, pour une
  demande à soi seulement. Refusés (422) : un jour passé, ou aujourd'hui après 8 h ; un rappel après l'échéance, ou une
  échéance ramenée avant un rappel ; sur une demande que porte la personne.
- `blocking` : l'auteur ne peut plus avancer sans elle. Lui seul le pose et le retire.
- `options` : 2 ou 3 réponses de 80 caractères au plus.
- `about` : la clé du sujet (40 caractères, `[a-z0-9.-]`). Une seconde demande ouverte du même auteur au même porteur
  sur le même sujet : **409**, `detail {code: "about_open", id, message}`.
- `queue` (`now`, `later`) et `after` (le fil qui précède, `null` pour la tête) : pour une demande à soi, en fin de
  « maintenant » par défaut. `owner` : une personne extérieure (un client) qui doit la faire avancer ; elle est alors
  hors des files, dans « j'attends ».
- `partOf` : la demande dont celle-ci est une étape, ou une autre de ses étapes. `startsAfter` : la demande à attendre, étape
  du même ensemble, autre demande ou question à la personne ; d'ici là, elle est en `later`. Déjà close, elle ne retarde rien ; une étape
  abandonnée du même ensemble : **409**. Sans `partOf`, pour une demande à soi.

**Un en-tête** : `{id, seq, version, kind, subject, author, channel, to, assignee, partner, responsible, delegate, status, queue, rank, starred, priority,
blocking, due, reminders, returnsOn, urgency, ref, owner, options, about, task, at, changedAt, closedAt, last {id, kind, author, channel, isNudge, why, at},
readers [{actor, upTo, unread, addressed}], partOf {id, subject, assignee}, startsAfter, steps [{id, subject, assignee, status, queue, startsAfter,
blocking, due, isToRead}]}`. Un fil lu avec ses messages donne aussi le `result` de chaque étape close. Une étape qui bouge
donne un nouveau `seq` à son ensemble. `assignee` est celui dont c'est le tour ; `responsible` répond de la demande, `delegate` la fait pour lui (déduits,
`threads.duty`) ; `blocks`, combien de demandes l'attendent. **Un message** : `{id, kind, author, channel, machine, session, text, choice, detail, to,
at}` ; `kind` vaut `message`, ou le geste qu'il note : `passee`, `rangee` (par un autre que son porteur : `detail`
porte ce qui change parmi `queue`, `priority`, `due`, `reminders` ; l'étoile : `{starred}` ; un rappel venu à son jour, sans
auteur, canal `rappel` : `{queue, reminder}`, et son texte le dit en clair ; une relance (modele.md, « Remise et réveil ») : `{nudge: true}`,
que l'en-tête dit par `last.isNudge` ; `last.why` dit pourquoi yah écrit au porteur d'une demande (canal `etapes`) : `awaited` (ce qu'elle attendait est clos), `late`, `blocked`, ou null ;
les étapes qui avancent, sans auteur, canal `etapes`, de même), `faite`, `abandonnee`,
`rouverte`. `version` ne change qu'avec l'état du fil ; un message ou une lecture ne lui donne qu'un nouveau `seq`.
`readers` liste les participants, et `unread` compte ce qu'un autre a écrit après `upTo` ; `addressed` : parmi eux, un message de la personne lui est adressé (`to`), ce qui le réveille même s'il ne porte pas la demande ; un rangement par un autre rôle n'y compte
que s'il met la demande en « maintenant » ou lui donne l'étoile, et ce que yah écrit de lui-même (canaux `rappel`, `etapes`) que tant qu'elle est ouverte.
Une relance seule est non lue, mais n'est pas dans les nouvelles.

**Quand, et ce qui presse** (`yah/agenda.py`, dans le fuseau de l'installation). Un client affiche ces deux champs, il ne
les recalcule pas :
- `returnsOn` : le jour où la demande revient d'elle-même en tête de « maintenant », ou `null`. C'est son premier rappel ;
  sans rappel, si elle est en « plus tard », trois jours avant son échéance (`noticeDays`). Une demande en `later` est donc *datée* si
  `returnsOn` est rempli.
- `urgency` : `high` (étoile, bloquante, échéance du jour ou dépassée, ou P1 à faire maintenant dont le jour est venu), `medium` (P2,
  de même) ou `low`. Le jour est venu quand un rappel est atteint ; sans rappel, trois jours avant
  l'échéance ; sans date, toujours. De nouvelles dates la remettent à plus tard. « À faire maintenant » : en `now`, ou chez la personne, qui n'a pas de files. Le jour de l'échéance, à minuit, le fil
  prend un nouveau `seq` sans changer de `version` : la relève suffit à garder une copie juste.

**Les réglages** (`yah/preferences.py`). Ces jours, l'heure des rappels, les couleurs et les délais sont choisis par la personne sur `/reglages`
(les valeurs dites ici sont celles de départ). `GET /preferences` rend `{version, rules, site, turnWakes, organisation, organisationId}` à une machine ; `organisation` : le nom de celle qui répond, à montrer (vide dans une installation à une seule personne) ; `organisationId` : ce qui la distingue de toute autre, tiré à sa création et gardé si elle est renommée ; `turnWakes` : dans une demande ouverte, un message ne réveille que celui dont c'est le tour ; `site`,
l'adresse des pages de yah, sans chemin ni barre finale. `rules` : `noticeDays`, `morning`,
`p1Reached`, `p1Undated`, `p2Reached`, `p2Undated` (`high`, `medium`, `low`), `redStarred`, `redBlocking`, `redDue`, `restMinutes`,
`infoWakes`, `nudges`, `screenMinutes`. Aucune machine ne les écrit. À chaque changement, toutes les demandes ouvertes prennent un nouveau `seq`.

**Le jour venu**, à partir de 8 h (`yah/recall.py`, un passage par minute) : la demande passe en tête de « maintenant », derrière
celles qui ont une étoile, ses rappels atteints sont retirés, et un message `rangee` sans auteur la met en Nouvelles de son
porteur. Plusieurs rappels passés pendant un arrêt de yah ne donnent qu'une annonce. Une demande qui attend une personne
extérieure (`owner`) n'a pas de file : elle arrive seulement en Nouvelles, et son échéance seule ne la ramène pas.
Ranger en `later` une demande dont l'échéance est à trois jours ou moins, sans rappel : **422**, elle reviendrait aussitôt.

**L'arrivée** d'une demande chez un rôle (ouverte, passée ou rouverte) : `queue` vaut `now` aussitôt, sans message
`rangee`. Elle va au bout ; une P1 ou une bloquante, derrière la demande en cours, les étoilées et les pressantes déjà en
tête. `queue` est `null` pour une demande close, qui attend une personne extérieure (`owner`), ou que porte la personne.
Tant que son porteur ne l'a jamais lue (son `upTo` dans `readers` est inférieur à `id`), elle est *à lire*, jamais en cours.

**Nouvelles** d'un acteur : les fils où il n'a pas lu le message d'un autre, sauf une demande à lire : elle n'est montrée que dans
sa file. Un message sur une demande déjà lue la montre aussi en Nouvelles, sans la sortir de sa file ; la clôture
d'une demande y arrive chez son auteur. Une demande close ne reçoit plus de message : on la rouvre.

**Qui peut quoi.** Un manager agit partout où un rôle placé sous lui le peut, tous groupes confondus.
- **Lire un corps** : les participants (auteur, destinataires, porteurs successifs, qui y a écrit). Ce qui est adressé
  à la personne se lit de tout poste, pour son bandeau, mais pas d'un agent (`/mcp`). Les en-têtes se lisent de toute machine.
- **Écrire** : les participants ; la personne, sur sa page, dans toute demande ouverte : elle en devient participante, et la
  suite va dans sa boîte. **Ranger, passer, clore** : le porteur. L'auteur peut seulement **retirer** sa demande
  (`abandonnee`), et en changer `priority`, `due`, `ref` et `blocking`. **Rouvrir** : l'auteur ou le porteur.
- Les rappels se posent comme on range : le porteur, ou un manager au-dessus de lui. La personne range, date et change la
  priorité de toute demande que porte un rôle, sur sa page (`POST /demande/{id}/quand`) ; le porteur l'apprend en Nouvelles.
- Passer (`assignee`, seul dans le `PATCH`) fait arriver la demande chez son nouveau porteur, avec ses rappels.
- **Les étapes** ([le modèle](modele.md#les-étapes)). Y ajouter : le porteur de l'ensemble, un manager au-dessus de lui, la personne sur
  sa page (`POST /demande/{id}/etape`), et qui en porte une ouverte ; sinon **403**. `partOf` et `startsAfter` vont seuls dans le
  `PATCH` ; `null` sort de l'ensemble, ou n'attend plus. Clore une demande qui a des étapes ouvertes : **409**,
  `detail {code: "steps_open", ids, message}`. Deux niveaux, une boucle, une étape chez la personne : **422**.
- **L'étoile** (`starred`, seule dans le `PATCH`) : le porteur ou un manager au-dessus de lui la posent quand la personne le
  demande, jamais l'auteur ; le fil garde qui l'a posée, et l'accueil le dit si ce n'est pas elle. La demande vient en « maintenant », devant celles qui n'en ont pas ; un rang ne classe un fil que parmi
  ceux de sa sorte. Une session ne la retire pas (**403**), ni ne range la demande en « plus tard » (**409**) :
  la personne la retire sur le site (`POST /demande/{id}/etoile`). Elle n'entre pas dans le fil en la posant : ses messages
  ne vont pas dans sa boîte. Close, la demande garde son étoile.
- Une session agit au nom de son rôle : sans rôle, **409** (`role_required`, qui nomme `/role <nom>`) ; un rôle
  inconnu ou archivé, **409** (`role_unknown`). Un acteur archivé ne reçoit rien (409).

**La personne seule répond** à ce qu'elle porte : une session reçoit **403**. Ses canaux, écrits sur chaque message :
- `page` : ses pages, derrière l'entrée de yah. C'est la seule preuve.
- `bandeau` : ce qu'elle tape dans le bandeau d'un poste, que le mod signale par `Yah-Channel: bandeau` (répondre, clore,
  rouvrir, lire ; jamais ranger ni dater, **403**). Il ne vaut la personne que **sur la machine de la session qui lui
  parle** : la dernière qui lui a donné la demande, ou celle qui l'a ouverte ; d'ailleurs, **403**, et la page répond. Limite connue et acceptée : côté mod, cette réponse ne naît
  que de sa saisie, jamais d'un outil ni d'un appel qu'une session peut faire ; côté serveur, rien ne le prouve
  au-delà de l'en-tête (README, « Ce que yah protège »).
- `invite` : ce qu'elle tape à l'invite d'une session, signalé par `Yah-Channel: invite` sur `POST /threads` seulement.
  C'est une demande à ce rôle, rangée en « maintenant », que la session clôt ; sa clôture n'entre pas dans ses
  nouvelles. **Elle ne vaut jamais accord** auprès d'une autre session.

**Son accord ne couvre que ce qu'elle a lu.** Sa réponse et sa clôture, par la page ou le bandeau, portent `upTo`, le
dernier message qu'elle avait sous les yeux (**422** sans lui). Si un autre a écrit depuis, **409**, `detail {code:
"thread_moved", message}` : on lui remontre le fil. Sur la page, elle peut aussi changer sa réponse, ou rouvrir une
demande qu'elle avait faite.

Aucun rôle, nom de session ou fiche ne s'appelle `personne` (403, 409). Un message `conversion`, sans auteur, est de
yah : il vient d'une installation d'avant les fils.

**Remise.** yah ne pousse rien vers une session : le mod relève les en-têtes et annonce ce qui est nouveau. `GET
/delivery` rend `{version, paused}` : en **pause**, aucun fil ne devient un tour et aucune notification ne part. La personne
seule la pose et la lève, sur `/reglages` ou par `yah pause` sur le serveur ; aucune route ne l'admet d'un jeton de
machine.

Auteur, session, machine et canal viennent du jeton, des en-têtes ou de l'assertion d'Access ; tout autre champ
déposé est refusé (422). Le texte devient une consigne pour la session qui le lit : le mod l'encadre. Rien n'est effacé.

## Outils des sessions

Les quatre outils d'une session (`send`, `role`, `task`, `ask`) : leurs consignes, leurs contrôles et leurs réponses sont
dans `yah/tools/`, une seule fois. Le client les déclare tels quels et transmet chaque appel.

- `GET /tools` → `{version, tools: [{name, description, inputSchema, here}]}`. `version` est une empreinte des consignes.
  `here` : les paramètres auxquels le client répond lui-même, sur sa machine (`role` : `name`, `adopt`, `unadopt`) ; yah
  les refuse.
- `POST /tools/{nom}`, corps `{arguments, confirmed?}`, avec `Yah-Role`, `Yah-Session` et, conseillé,
  `Idempotency-Key` → `{text, threads, then, version}` :
  - `text` : la réponse, telle que la session la lit ;
  - `threads` : les en-têtes des fils changés ou lus, à ranger dans le cache du poste ;
  - `then` : ce que le client fait ensuite sur sa machine : `{take: <rôle>}` prend ce rôle, `{adopt: <groupe>}` adopte ce
    groupe ;
  - `version` : autre que celle du client, il relit `GET /tools`.

**Refus** : **422**, `detail` est une phrase écrite pour la session, et rien n'est écrit. **404** : pas d'outil de ce nom.

**À confirmer par la personne** (archiver, rouvrir ou renommer un rôle, créer un groupe, créer le rôle d'une session qui n'en a
pas) : **409**, `detail {code: "confirm", title, message, options}`, et rien n'est écrit. Elle n'est posée que pour un geste que yah accepterait. Le client pose la question ; à la
première option, il renvoie le même appel avec `confirmed: true`. Il ne laisse jamais la session poser `confirmed`
elle-même ; comme pour l'en-tête du bandeau, yah ne peut pas le prouver.

**Une lecture pose l'accusé** (`send` read, `task` get) dans la même transaction que la réponse. Avec la même
`Idempotency-Key`, une réponse perdue se redemande : les messages ne passent pas pour lus sans avoir été montrés.

`task` et `send` désignent une demande par son numéro ; un à trois chiffres désignent la demande ouverte du rôle qui finit
ainsi, et sont refusés s'il y en a plusieurs.

**Par MCP**, pour un agent sans le client (Codex…) : `POST /mcp`, transport HTTP, versions 2025-03-26 à 2025-11-25, sans
flux ni état gardé. L'agent a son propre jeton (`yah agent add <nom> <rôle>`), à mettre dans sa configuration avec ce que
demande l'entrée de yah. Ce jeton ne tient qu'un rôle et n'ouvre que cette route (**403** ailleurs) ; celui d'une machine
n'y entre pas (**403**). L'agent écrit aux autres, tient ses demandes et interroge la personne. Il lit les rôles et les
textes sans pouvoir les changer : ce sont des consignes pour les sessions. Un refus de l'outil revient avec `isError`.
En ligne, il n'entre que par la porte des machines (`YAH_DOOR`), derrière Cloudflare Access ; `yah machine revoke <nom>` le retire.
Rien ne lui est annoncé : il lit ses demandes (`task`).

## Les tâches dans l'application

Réservé à la personne (`yah/routes/task_api.py`, formes dans `site/src/api/schema.ts`). Chaque tâche porte `can`, les gestes permis maintenant : l'écran ne
montre qu'eux. Chaque geste rend la tâche telle qu'elle est après lui.

| Appel | Effet |
|---|---|
| `GET /api/flow?days=` | pour le graphe, sur `days` jours (1 à 30, 7 par défaut) : `loads [{name, open, done}]`, les tâches de chaque agent ; `exchanges [{sender, to, messages}]`, les messages de l'un à l'autre, un lien par sens, `null` pour la personne. Des nombres et des noms, aucun texte |
| `GET /api/tasks?which=&group=&role=&q=` | `open` (défaut) : ce que portent les agents, le plus pressant d'abord ; `mine` : ce qu'elle porte ; `closed` : ce qui est fini, par pages : `next` se redonne en `after`, `limit` 40 par défaut ; `status` (`faite`, `abandonnee`), `family` (`roles`, `person`, `self`), `infos=true` pour y mêler les infos, et `excerpt` quand le mot cherché n'est que dans un message |
| `GET /api/tasks/{n}` | la tâche entière : ses messages, ses étapes, `version` et `upTo` |
| `POST …/answer` `{text?, choice?, upTo}`, `…/done` `{text?, upTo}`, `…/close` `{upTo}` | la clore ; 409 si un message est arrivé après `upTo` |
| `POST …/hand-over` `{text?, upTo}` | « Non, fais-le toi » : l'agent qui la lui confiait la porte seul, et la clôt |
| `POST …/delegate` `{role, text?, upTo}` | avec `YAH_DELEGATES` : elle confie à cet agent une tâche qu'elle porte ; il la fait et la clôt, elle en répond toujours |
| `POST …/put-off` `{until, upTo}` | « Lu » sur une tâche à faire un autre jour : elle ne l'attend plus et revient ce matin-là. `until` `null` : elle revient maintenant |
| `POST …/undo`, `…/reopen` `{text, upTo}` | revenir sur « C'est fait » ; rouvrir, ou changer sa réponse |
| `POST …/messages` `{text, upTo, to?}`, `…/read` `{upTo}`, `…/resume` | écrire sans clore ; marquer lu ; relancer l'agent |
| `POST …/star` `{on}`, `…/when` `{when, due?, reminders?, priority?, version}` | la ranger ; `when` donne toutes ses dates, une date absente est retirée ; 412 si elle a changé depuis `version` |
| `POST …/steps` `{subject, role, text?}`, `…/assign` `{role, text?, version}` | lui ajouter une étape ; la confier à un autre agent. Avec `YAH_DELEGATES`, une étape peut être à elle (`personne`), et une tâche qu'elle porte se découpe |

**Les nouveaux écrans** (éteints sans `YAH_SCREENS=1`) : `/taches`, `/taches/{n}`, `/groupe` et `/groupe/{g}` sont rendues par l'application, `/demande/{n}` et `/boite/{n}` mènent à
`/taches/{n}`, `/projet/{g}` à `/groupe/{g}` (« _ » garde sa page), et le menu a quatre lieux (Pour moi, Agents, Tâches, Groupes), sur les pages du serveur aussi. La page dit à l'application qu'ils sont allumés par `data-screens="new"`.
Éteints, `/taches/{n}`, `/groupe` et `/groupe/{g}` répondent 404, et le reste ne change pas.

## La fiche d'un agent dans l'application

Réservé à la personne (`yah/routes/agent_api.py`). `can` dit ce qui se change maintenant, `archiveBlocked` pourquoi il ne s'archive pas. Chaque changement rend l'agent.

| Appel | Effet |
|---|---|
| `GET /api/agents/{rôle}`, `…/card/{v}` | sa fiche, ses versions, son nom, sa place ; une ancienne version de sa fiche |
| `GET /api/agents/choices`, `GET /api/models` | les groupes et les équipes où le ranger ; les modèles de rôle |
| `POST /api/agents` `{name, group, team?, under?}` | le créer ; `group` « _ » : transverse |
| `POST …/card` `{text, version}` | écrire sa fiche, sur la version de `card` (0 pour la première) ; 412 si elle a changé |
| `POST …/place` `{group, team, helps, version, under?}`, `…/name` `{name, version}`, `…/archive` `{version}` | sur la version de l'agent ; `place` rouvre un agent archivé ; `under`, l'agent sous qui le placer, l'emporte sur `team` |
| `POST …/private` `{isPrivate}` | le cacher aux autres personnes de son groupe, ou le leur montrer à partir de maintenant ; 404 sans `YAH_PLACES=1`, 409 s'il est déjà connu de l'une d'elles, en disant où |
| `POST …/long-name` `{longName}`, `…/team` `{name?, lead?}` | son nom long (vide : aucun) ; l'équipe qu'il dirige |

Montrer de nouveau un rôle privé demande une connexion récente : 403, avec l'en-tête `Yah-Reason: connexion-recente`, sinon.

## Un groupe, et une tâche neuve, dans l'application

Réservé à la personne (`yah/routes/group_api.py`, `yah/groups.py`). `can` dit ce qui se change maintenant, `archiveBlocked` pourquoi il ne s'archive pas. Chaque changement rend le
groupe. « _ » n'est pas un groupe : 404.

| Appel | Effet |
|---|---|
| `GET /api/groups/{g}` | son état, sa couleur et celles possibles, son dossier, `brief` et `current` (texte, version, auteur, date), `people` (les autres personnes qui le lisent), `archive` (ce qu'archiver ferait) |
| `POST /api/groups` `{name, folder?}` | le créer |
| `POST …/text/brief`, `…/text/current` `{text, version}` | écrire ce texte, sur sa version (0 pour la première) ; 412 s'il a changé |
| `POST …/folder` `{folder, version}`, `…/color` `{color}` | null : aucun |
| `POST …/archive` `{stamp}` | sur `archive.stamp` ; 412 si quelque chose a changé depuis, 409 s'il est retenu |
| `POST …/reopen` `{roles, version}` | avec ceux de `archivedRoles` qu'elle choisit |
| `POST /api/tasks` `{subject, text?, role?, human?, group?}` | une tâche à un agent, à une personne de `group`, aux deux, ou à elle-même (`human` : « personne ») ; rend la tâche |

## La recherche, les réglages et les archives dans l'application

Réservé à la personne (`yah/routes/account_api.py`).

| Appel | Effet |
|---|---|
| `GET /api/search?q=` | les tâches ouvertes et finies (20 de chaque), les agents, les groupes et les textes (30) où sont tous les mots |
| `GET /api/settings`, `POST` `{version, rules}` | les réglages, leurs dernières versions, la pause, `devices [{id, label, since, lastSentAt, isRefused}]` (les appareils inscrits aux notifications ; `id` : SHA-256 de leur adresse d'envoi, que `POST /push/subscriptions/remove` accepte au lieu de `endpoint`) ; 409 s'ils ont changé depuis `version` |
| `POST /api/settings/pause` `{on}` | mettre ses agents en pause, ou les laisser reprendre |
| `GET /api/archives` | les groupes archivés, et les agents archivés seuls |

## Sessions

| Appel | Effet |
|---|---|
| `PUT /machines/{m}/sessions` `{"sessions": [...], "mod": "0.67.0", "live"?: {"active", "allowed"}}` | remplace la liste de la machine `m` (seulement avec le jeton de `m`) |
| `GET /sessions?since=<seq>` | les listes de toutes les machines, avec `published_at`, `stale`, `mod` et `open` pour chaque session ; 304 si rien n'a été publié. À côté, `departures` : `[{role, at, machine, sid}]`, la dernière fois qu'une session a quitté chaque rôle actif pour un autre, ou pour aucun. yah le constate entre deux publications ; un renommage n'en est pas un. Un rôle quitté ne se rouvre pas sur une conversation plus ancienne |
| `GET /team` | l'équipe d'un coup (ci-dessous) ; pas de 304 |
| `GET /machines/{m}/closings` | `{closings: [{id, role, sid, at}]}` : ce que le chef d'une équipe demande de fermer ici (ci-dessous) |
| `POST /machines/{m}/closings/{id}/take` | la machine prend cette demande, une fois : `{id, role, sid}` ; **410** trop tard, déjà prise, du travail est arrivé au rôle, ou pas pour elle |
| `POST /machines/{m}/closings/{id}/refuse` `{"code"}` | elle l'a prise et n'a pas fermé : `working`, `asking`, `typing`, `gone`, `failed` |
| `GET /machines/{m}/openings` | `{openings: [{id, role, at}]}` : ce que la personne demande d'ouvrir ici (ci-dessous) |
| `POST /machines/{m}/openings/{id}/take` | la machine prend cette demande, une fois : `{id, role}` ; **410** trop tard, déjà prise, ou pas pour elle |
| `POST /machines/{m}/openings/{id}/refuse` `{"code"}` | elle l'a prise et n'a pas ouvert : `held`, `left`, `sessions`, `memory`, `account`, `folder`, `conversation`, `failed` |
| `WS /machines/{m}/screens/live` | l'écran des sessions regardées, en direct ; leurs conversations aussi avec `?talks=1` (ci-dessous) |

**La conversation en direct** : les derniers échanges, qui ne partent que pendant que la personne les regarde. Avec `?talks=1`, la même
liaison que l'écran les porte : yah dit `{"watch": [sid], "talks": [sid]}`, les écrans puis les conversations regardés ; la machine envoie
`{sid, turns: [{who, text, at}]}` à chaque changement, 40 tours au plus et 8 000 caractères par texte, ou `{sid, unsaid}` : `setting`,
`closed`, `sign`. `who` : `person` (ce que la personne a tapé), `session` (ce que la session lui a écrit), `step` (ce qu'elle a fait, en
une ligne, sans commande ni résultat). La page les reçoit par `GET /api/sessions/{sid}/talk`, un flux réservé à la personne. Une machine
sans ce programme les envoie par son extension : `GET /machines/{m}/talks` rend `{watched: [sid]}` (vide si le programme s'en charge), et
`PUT /machines/{m}/talks/{sid}` prend `{turns}`, ou répond 409 si personne ne regarde.

**Ouvrir depuis la page** (`yah/openings.py`). La personne seule le demande, pour un rôle fermé (`POST /api/roles/{rôle}/open`, sans corps). yah retient la
machine où il a tourné en dernier ; elle prend la demande dans les 10 minutes, avant d'ouvrir, puis ouvre d'après son propre registre et avec toutes les gardes d'un
réveil. Rien d'autre que le nom du rôle ne lui vient de yah, et rien d'autre qu'un code n'en revient. Pas de nouvel essai : la personne redemande. 10 par heure. Une demande s'efface après 90 jours.

**Fermer la session d'un rôle** (`yah/closings.py`). Le chef direct du rôle seul le demande (outil role, `close`), pour une session au repos, sans demande en
« maintenant », où la personne n'a pas écrit depuis 30 minutes et qui n'attend rien d'elle. yah vise la session ouverte (`sid`) ; sa machine prend la demande dans
les 10 minutes, regarde de nouveau, puis ferme celle-là et aucune autre. La conversation est gardée, et une demande la rouvre. Rien ne se ferme sans ce geste. 30 par heure.

**Les modèles de rôle** (`yah/models/*.md`) : ce qui revient d'un projet à l'autre pour
coo, cto, infra, ship et ui. `GET /models` les rend, `{models: [{name, line, body}]}`. Ils servent d'inspiration à qui
écrit ou complète une fiche : aucune fiche n'y est reliée, aucune session ne les reçoit d'office. Ils se changent par un
commit, et ne citent ni client, ni personne, ni serveur.

**L'écran en direct** (`yah/direct.py`). Un programme de la machine tient cette connexion avec le jeton de la machine ; un navigateur n'y
entre pas. yah dit quelles sessions sont regardées, `{"watch": [sid]}`, à la connexion, à chaque changement et toutes les 20 s (la machine l'oublie au bout de 60 s), et rien d'autre : ni
touche, ni commande, ni terminal. La machine envoie l'écran entier quand il a changé, `{sid, cols, rows, cursor, lines}`, une ligne par
chaîne, avec les seuls codes de couleur et de style ; ou `{sid, refused}` : `terminal`, `setting`, `closed`, `mask`, `sign`. Un message d'une autre forme
ferme la connexion ; une nouvelle connexion de la même machine remplace l'ancienne. La machine retire les secrets de forme connue
avant l'envoi : c'est un filet, pas une garantie. yah ne garde que le dernier écran, en mémoire, tant qu'une page le montre ; la page n'en reçoit que les lignes
changées (`GET /api/sessions/{sid}/screen`, réservé à la personne, revérifiée toutes les 20 s).

Écran et conversation (`yah/direct.py`) ne vivent qu'en mémoire : ni base, ni journal, ni sauvegarde. Ils s'effacent à la fermeture de
la page. Aucune route ne les rend à une machine. yah masque aussi les secrets de forme connue d'une conversation, sans garantie.

**Version du mod.** Une publication peut donner `mod` : la version du mod sur le disque de la
machine (`plugin.json`). Chaque session peut donner la sienne, `mod` : celle qu'elle a chargée, plus
ancienne tant qu'elle n'a pas rechargé. La forme est `x.y.z` (1 à 4 chiffres chacun) ; un champ absent
ou `null` signale un mod plus ancien. Les deux reviennent tels quels dans `GET /sessions`, et celle de la
machine dans `machines` de `GET /team`. Le mod en déduit la dernière version connue : la plus haute que
publient les machines.

**Le direct d'une machine.** Une publication peut donner `live` : `active`, le programme qui envoie écrans et conversations tourne ;
`allowed`, les réglages de la machine en ouvrent au moins un. Jamais lesquels. `GET /team` le rend avec `linked` : ce programme est relié
à yah en ce moment. `null` : la machine ne le dit pas.

Une session : `sid`, `role`, `name`, `group`, `state` (`working`, `waiting`, `idle`), `waiting`
(`question`, `reply` ou null), `closedAt`, `at`, `typedAt`, `stateAt` (facultatif : depuis quand elle est dans son état, en ms ;
en attente, l'heure de sa question ou de la fin du tour attendu, sinon le début du dernier tour ou sa
fin), `renders` (facultatif : les machines de rendu qui l'affichent, 8 au plus ; le `YAH_RENDU` de chaque
client tmux attaché, `?` pour un client qui ne le dit pas ; hors tmux, sa propre machine ; liste vide,
affichée nulle part), `link` (facultatif : la conversation dans Claude, `https://claude.ai/code/session_…`), `startup` (facultatif : un programme tient sa conversation, arrêté au démarrage par une question de Claude Code ; `trust`, son dossier `cwd` n'est pas encore approuvé ; `screen`, une autre), `awaits` (facultatif : ce qui la fera reprendre seule, son tour fini ;
`{"kind": "work", "since"}` pour un travail de fond, cru 6 heures, `{"kind": "wakeup", "since", "until"}` pour un réveil prévu, cru jusqu'à 5 minutes après ; null dès qu'un tour
commence ; jamais la commande : son rôle n'est alors pas dit à l'arrêt). Pour la rejoindre ou la reprendre
(page « équipe »), facultatifs : `cwd` (son dossier de travail, chemin
absolu, 1 024 caractères au plus, sans caractère de contrôle), `resumable` (`false` : fermée, et sa conversation n'est
plus sur le disque ; elle compte comme dernière session du rôle, mais ne se reprend pas) et `terminal`, l'une de deux formes
seulement : `{"kind": "tmux", "session": "<nom>"}` (1 à 120 caractères) ou
`{"kind": "kitty", "listen": "<KITTY_LISTEN_ON>", "window": <entier ≥ 1>}` (`listen` : « unix:… » ou
« tcp:… », 1 à 250 caractères imprimables après le préfixe ; un identifiant de fenêtre n'est unique que
dans son instance de kitty). Rien d'autre : 422. Comme toute la liste, ils sont
lisibles par toutes les machines. Le mod garde dans sa liste au moins la dernière session fermée
de chaque rôle, avec `closedAt` et `cwd` : c'est elle qu'on propose de reprendre. Une session est **ouverte** si `closedAt` est vide et que sa machine a publié
depuis moins de 5 minutes : le mod republie au moins toutes les 2 minutes.

**L'équipe** (`GET /team`, `yah/team.py`) se déduit de ce que yah tient déjà :

```json
{"groups": [{"group": "atelier", "color": "violet", "roles": [{
    "role": "atelier cto", "formerNames": [], "group": "atelier", "manager": "atelier coo", "rank": 2048, "version": 4, "card": true,
    "open": [{"machine": "serveur", "sid": "…", "state": "working", "terminal": {"kind": "tmux", "session": "atelier cto"}, "cwd": "/data/atelier", "renders": ["portable"], "…": "…"}],
    "resume": null,
    "now": {"id": 57015, "subject": "Coder les fils", "starred": true, "priority": "P1", "blocking": false,
            "due": null, "urgency": "high", "changedAt": 1797900000000},
    "urgent": {"count": 2, "first": {"id": 57015, "subject": "Coder les fils", "…": "…"}},
    "state": "working", "since": 1797900000000, "stalledSince": null, "waitsOn": ["infra"],
    "counts": {"news": 1, "infos": 0, "now": 3, "later": 2, "waiting": 1},
    "waitsPerson": {"open": 1, "blocking": 0}}]}],
 "alone": {"open": [], "waitsPerson": {"open": 0, "blocking": 0}},
 "machines": [{"machine": "serveur", "published_at": 1797804765084, "stale": false, "mod": "0.67.0", "live": {"active": true, "allowed": true, "linked": true}}]}
```

- Les rôles sont les rôles actifs, par rang, avec ou sans fiche (`card`). S'y ajoutent ceux qu'une session
  ouverte fait apparaître sans que yah les connaisse : rangés dans le groupe qu'elle déclare, sinon dans un groupe `null`, en dernier, avec `rank` et `version` à `null`.
- `manager` : le nom de son manager, d'un autre groupe au besoin, ou `null` (aucun, ou archivé).
- `version` est celle du rôle, pour `PUT /actors/{rôle}`.
- Un rôle archivé n'y est pas ; une session ouverte à son nom, ou ce qu'il attend encore de la personne, passent dans `alone`.
- `open` donne chaque session ouverte du rôle, toutes ses données plus `machine`.
- `resume` n'est rempli que si aucune session n'est ouverte : c'est la session fermée la plus
  récente du rôle, toutes machines confondues (`machine`, `sid`, `cwd`, `closedAt`, `resumable`).
- `now` est la demande en cours du rôle, la première de sa file « maintenant » qu'il a lue, ou `null` ; `counts`, le nombre de fils
  dans chacune de ses quatre vues, et `infos`, ceux des nouvelles qui ne demandent rien ; `waitsPerson`, ses demandes qui attendent la personne aujourd'hui, et combien le bloquent : celle remise à plus tard, ou qui en attend une autre, n'y compte pas.
- `urgent` : ce que le rôle a à faire d'abord (`urgency: "high"`), en nombre, et la plus pressante dans `first` (mêmes
  champs que `now`, ou `null`) : l'étoile, puis ce qui bloque, puis l'échéance atteinte, puis les P1.
- `state` : l'état du rôle, à afficher tel quel (lexique) : `waiting`, `working`, `idle` ou `closed`. `since` : depuis quand ;
  fermé, `null` s'il n'a pas tourné ces deux derniers jours.
- `stalledSince` : depuis quand la session est au repos avec cette demande en cours (lexique), ou `null`. Session fermée : sa fermeture, ou à
  défaut le dernier changement de la demande.
- `waitsOn` : chez qui le rôle a des demandes ouvertes, les bloquantes d'abord ; jamais la personne, comptée dans `waitsPerson`.
- `alone` regroupe les sessions ouvertes sans rôle, et ce qu'attendent de la personne d'anciens auteurs sans rôle.
- Une session fermée d'un rôle que yah ne connaît pas n'apparaît pas.
- Une session d'une autre machine qui se dit d'un rôle réservé n'apparaît pas, ni ouverte ni à reprendre.
  Une publication dont `at`, `typedAt`, `stateAt` ou `closedAt` est à plus de 5 minutes dans le futur est refusée
  (422) : une date à venir ferait passer une session pour la plus récente.

## Groupes réservés

| Appel | Effet |
|---|---|
| `GET /reservations` | `{reservations: [{group, machine}]}` : les groupes réservés à une machine |

Un groupe peut être réservé à une machine (par exemple celui d'une session root). Depuis toute autre machine, yah refuse alors (403) : d'écrire ou
de changer un de ses textes (brief, en cours, fiches de rôle, y compris par `/batch`), son
statut ou son dossier, d'y faire entrer un rôle ou d'en déplacer, ranger ou archiver un, même depuis le
centre, et tout ce qui se fait sous `Yah-Role` = un de ses rôles (fils, textes). Ses rôles sont ceux dont il est le groupe, avec ou sans fiche, archivés
compris. La page d'édition, ouverte à la personne seule, garde la main sur ses textes. Une session d'une autre
machine qui se dit d'un de ses rôles n'est pas montrée dans l'équipe. La réservation se pose et se lève seulement
par `yah group` sur le serveur, sous le propriétaire de la base : le service ne fait que la lire
(`group_reservations`), aucune session ne la lève. Le groupe `_` ne se réserve pas. Côté mod :
ne pas prendre un rôle réservé ailleurs, et ne pas y annoncer ses fils.

## Pages, idempotence, tailles

**Pages.** `/texts` et `/threads` rendent `limit` éléments au plus (100 par défaut, 500 au plus, 422 au-delà), avec
`more: true` quand il en reste ; une page de `/texts` fait aussi 2 Mio de corps au plus (un élément au moins).
`/texts` : avec `more`, `seq` est celui du dernier élément rendu, d'où repartir (`since=seq`) ; sans `more`, c'est le
repère courant. `/threads` : la suite se relève avec le même `since` et `after=<dernier seq>` ; garder `seq` pour la
relève suivante une fois `more` faux.

**Idempotence.** Ouvrir, écrire, clore et rouvrir un fil, et appeler un outil, admettent `Idempotency-Key: <uuid>`. Une seconde requête de la
même machine avec la même clé dans les 7 jours rend la même réponse sans rien refaire ; 422 si la requête (corps,
rôle, session et canal) diffère ; 400 si la clé n'est pas un uuid.

**Tailles** (256 Kio = 262 144 octets au plus, 422 au-delà) :
- un message : les octets UTF-8 du seul champ `text` (ou `result`) ;
- un texte de groupe ou une fiche : les octets UTF-8 de `body`.

## Charge

Chaque session interroge yah toutes les 30 s. `/texts`, `/sessions` et `/threads` répondent 304 en
comparant `since` à un repère gardé en mémoire, relu en base au plus toutes les 5 s ; le jeton
reconnu est gardé en mémoire une minute. Un 304 ne coûte donc aucune requête à la base.

## Retoucher des textes en bloc

`scripts/fiches.py pull <groupe>|tout <dossier>` tire les textes dans un dossier neuf
(`<groupe>/brief.md`, `current.md`, `<groupe>/roles/<rôle>.md`) ;
on les modifie avec n'importe quel outil, puis `scripts/fiches.py push <dossier>` (`--dry-run` pour voir)
envoie en un seul `POST /batch` chaque texte modifié sur la version tirée, et la nouvelle fiche
d'un rôle qui existe déjà. Un texte changé dans yah entre-temps, ou refusé : rien n'est écrit. Un fichier supprimé du
dossier ne supprime rien. L'environnement (adresse, jeton, session, rôle, en-têtes Access) : `scripts/yahapi.py`.

**Un programme qui réveille son rôle** (`scripts/reveiller.py`). Éteint par défaut : sans `YAH_PROGRAMMES=1`, **403**. Un rôle décide lui-même de ce qu'il surveille et de comment. Son programme n'écrit à yah que lorsqu'il y a
quelque chose à faire : une demande à ce rôle seul (`isProgramme` : elle arrive non lue, donc ouvre sa session si elle est fermée), et une seule par sujet (`about`, obligatoire) tant qu'elle est ouverte.
Close, le même sujet ne se rouvre pas avant six heures ; six demandes par jour au plus pour un rôle, tous sujets confondus : **429** au-delà.
Il n'a pas de jeton à lui : il se sert de la connexion de sa machine, celle que l'extension y garde.

## Le service en ligne

`yah.host:create_host`, au lieu de `yah.app:create_app`, sert plusieurs personnes ; ses réglages sont en tête de `yah/host.py`. Une machine y ajoute
`/m/<espace>` à l'adresse de yah (`url` de son client) ; tout ce qui précède vaut ensuite sans changement. Hors de `/m/`, aucun jeton de machine n'est
lu ; dessous, aucune personne n'est reconnue. Une personne entre par le service de connexion, second facteur compris, pour 30 jours sur cet appareil, et ne trouve que son espace. Le
service ne répond qu'à l'adresse de `YAH_ORIGIN` (`/health` à part), et borne ce qu'il lit à 16 Kio, 64 Kio pour `/mcp` et les demandes entre personnes.
Aucun jeton durable n'y vaut (`yah machine add` est refusé, sauf dans une seconde organisation derrière la porte) : une machine entre par sa clé, quand la page qui l'approuve existera.

Une seule personne peut garder ses machines à jeton durable : `YAH_DOOR` (`yah/door.py`) nomme son premier espace et leur donne une seconde adresse, derrière Cloudflare Access. Ses
autres organisations y entrent sous `/m/<nom>`, chacune avec ses jetons. Leur
client n'y change rien, et seuls y passent les jetons de service nommés et les routes d'une machine ; l'espace n'a alors plus d'adresse sous `/m/`, et un navigateur y est renvoyé à `YAH_ORIGIN`. Une base occupée répond 503, avec
`Retry-After` : la requête est à refaire. Un tel jeton se retire par `yah machine revoke` ; il ne se renouvelle pas.

Un service tient seul sa base : un second refuse de démarrer, et celui qui l'a perdue s'arrête. Revenir à une version antérieure demande de relancer le
`yah migrate` de celle-ci, qui ré-accorde ses droits exacts ; sans lui, `/health` rend 503.

**Entre deux personnes** (`/personnes`) : l'une donne un code, l'autre le saisit, et elles peuvent se demander quelque chose. Le texte de l'autre reste une
citation ; un rôle ne se nomme que si sa personne l'a ouvert, et la demande passe d'abord par elle.

**Un humain dans un groupe** (`/groupes`, règles dans `yah/humans.py`, éteint sans `YAH_HUMANS=1`) : la personne de l'espace fait entrer quelqu'un à qui elle est liée
(`/groupes/membres`) ; l'autre voit le groupe sur `/groupes/chez?c=<compte>&g=<groupe>`, demande (`/groupes/demander`), répond ou clôt (`/groupes/geste`). Ces quatre adresses sont sa
seule porte : aucune requête n'entre dans l'application de l'espace où elle est invitée. Le canal de ce qu'elle écrit est `membre`.
Avec `YAH_PLACES=1` : `/groupes/membres` prend `place` (`intervenant`, `observateur`), à l'entrée comme pour la changer, et `account` répété pour plusieurs personnes d'un coup (toutes, ou aucune) ; la personne de l'espace ouvre une seule tâche à quelqu'un, ou la
ferme (`/groupes/taches` : `account`, `id`, `gesture` `ouvrir` ou `fermer`, `upTo` le dernier message lu), et l'autre la lit sur `/groupes/tache?c=<compte>&n=<numéro>`. `GET /api/groupes`
donne alors aussi `people` (à qui ouvrir) et `alone` (ce qui lui est ouvert), et une tâche dit `openedTo`.

**L'adresse d'une organisation** : `/o/<nom>/…` mène à la même chose que sans préfixe, dans l'organisation nommée, si elle est à la personne connectée ; toute autre répond 404.
`GET /api/organisations` rend les siennes, `[{name, href, isHome, waiting}]` (`waiting` : ce qui y attend un geste d'elle). Une application met `href` devant les adresses d'un espace (`/api/…`, `/boite/…`), dès aujourd'hui, pour ne rien
refaire quand une personne en tiendra plusieurs. Les pages du service (`/compte`, `/personnes`, `/projets`, `/groupes`, `/api/groupes`, `/api/membres`, `/api/compte`, `/api/chez/…`, `/entrer`) n'ont pas de préfixe, et
l'adresse sans préfixe reste celle de sa première organisation. Les autres
n'ont qu'elle : ni lien, ni invitation, ni projet partagé, et `/api/membres` ne parle que de la première. Sous leur préfixe répondent `/api/…`, `/app/…` et, avec `YAH_SCREENS_SUITE=1`,
les pages de l'application (`host.APP_PAGES`), en lecture, leurs renvois compris : une page dont les liens n'ont pas de préfixe (`/historique`, `/edit`) agirait sur la première.

**Son compte** (`GET /api/compte`, `yah/account_page.py`) : `name, hasSpace, assistantAddress, assistants [{client, name, since}], mail {address, isOn}` ; `since` nul, cet assistant n'entre pas ; `mail` nul, ce
compte ne reçoit pas de récapitulatif. `POST /api/compte/assistant` `{client, isOpen}` et `/courriel` `{isOn}` rendent le compte ; ouvrir un assistant demande une connexion récente. `/sortir-partout` rend `{areDevicesSilent}`.

**Ce que voit une personne invitée** (`yah/guest_api.py`, éteint sans `YAH_HUMANS=1`) : ce que montrent `/groupes/chez` et `/groupes/tache`, rien de plus. `GET /api/chez/groupe?account=&group=` rend
`account, owner, group, color, place, canWrite, agents [{name, open}], brief, current, tasks` ; `GET /api/chez/tache?account=&id=`, une seule tâche ouverte : `account, owner, task`. Une tâche dit `hidden` quand son
texte ne se lit pas (`personne`, `prive`, `ailleurs` ; `avant`, sa suite se lit), et `can` : `ecrire`, `faite`, `abandonnee`. `POST /api/chez/demander` `{account, group, title, text?, to?}` et `/geste`
`{account, group?, id, gesture, text?, version?}` (sans `group`, la tâche ouverte seule ; `version` pour clore) rendent la page telle qu'elle est après.

Sous `YAH_SCREENS_SUITE=1`, `/compte`, `/groupes/chez` et `/groupes/tache` rendent l'application, et le service sert ses fichiers (`/app/assets/…`) à une personne connectée sans espace à elle.

**Les membres** (`GET /api/membres`, `yah/members_page.py`, éteint sans `YAH_PLACES=1`) : pour la personne de l'espace seule, `members [{account, name, link, groups [{group, place, since}],
tasks [{id, title, since}]}]` (ceux à qui elle est liée, même sans aucun groupe ; `tasks` : ouvertes seules), `groups` (où faire entrer), `places`, `roles {active, private}`
et `invited [{id, group, address, expiresAt}]`, `canInvite` (les invitations par lien sont allumées). Chaque geste y rend la liste : `POST /api/membres/place` `{accounts, group, place}` (toutes ces personnes, ou aucune), `/retirer` `{account, group}`, `/ouvrir` `{account, id, upTo}` et
`/fermer` `{account, id}` pour une tâche seule. Ouvrir demande une connexion récente (403, `Yah-Reason: connexion-recente`) ; une place déjà tenue se dit (409, `Yah-Reason: deja`).
Avec `YAH_INVITATIONS=1`, `POST /api/membres/inviter` `{group, address}` invite comme intervenant et ajoute à la liste `link`, à envoyer soi-même et rendu cette seule fois, et `until` ;
il demande une connexion récente. `/annuler` `{id}` retire une invitation en cours. Éteintes, ces deux adresses répondent 404. Un départ part de `/personnes/couper` (`link`).

**Couper le lien** (`yah/leaving.py`) : chacun sort des groupes de l'autre et des tâches qui lui étaient ouvertes seules. Ce qu'il portait seul revient à qui l'avait demandé,
abandonné ; ce qu'il portait avec un agent reste à l'agent. Le geste est signé de qui a coupé. Un espace occupé à ce moment est repris par l'horloge des entrées, toutes les dix
minutes, sur la seule preuve d'un lien coupé ou d'un compte fermé.

**Inviter dans un groupe par un lien** (`yah/entry_page.py`, `yah/commons/entries.py`, éteint sans `YAH_INVITATIONS=1` et `YAH_HUMANS=1`) : depuis la vue « Équipe » du groupe, la
personne de l'espace donne une adresse e-mail et reçoit un lien à envoyer elle-même. Il sert une fois, trois jours au plus, pour cette adresse et ce groupe. La personne invitée
l'ouvre (`/invitation`), prouve son adresse et un second facteur au service de connexion, donne son nom et clique pour entrer (`/invitation/nom`) : son compte, le lien entre les deux
et son entrée se font là. Une coupure entre les deux bases se reprend par le même lien et le même compte. La personne de l'espace en est avertie, et retire l'accès de la même page.
Le secret du lien est après le « # », jamais dans une adresse envoyée au serveur ; yah efface l'adresse e-mail dès que l'invitation ne vaut plus.
Le lien entre les deux comptes né d'une invitation se coupe quand la personne n'est plus dans aucun groupe, y compris quand son dernier groupe est archivé : la réinviter ensuite.

**Le récapitulatif par e-mail** (`yah/post.py`, éteint sans ses cinq réglages `YAH_MAIL_…`) : au plus un par heure d'horloge et par personne, aucun quand rien ne l'attend.
Il dit ce qu'elle doit faire et ce qu'on a répondu à ses demandes : le titre, ce qui a changé, qui, et l'adresse ; aucun texte d'échange. Ce qu'elle a lu, traité ou vu clore n'y est
pas, ni ce qui est arrivé il y a moins de 15 minutes, qui attend l'heure suivante. L'adresse est celle du compte de connexion, relue à chaque connexion, et gardée
pour les seuls comptes de `YAH_MAIL_TO` ; s'assurer avant d'y ajouter quelqu'un que cette boîte est bien la sienne. Un titre qui dit « confidentiel » n'y est pas repris. Chacun l'arrête et le reprend sur `/compte` (`POST /compte/courriel`) ; il repart de ce jour. Un envoi manqué se refait à l'heure suivante.

**Les projets partagés** (`/projets`, règles dans `yah/commons/shared.py`) : une même liste de tâches pour des personnes liées et les rôles que chacune y fait entrer.
L'outil `project` y donne accès aux sessions (`list`, `add`, `update`), au nom de leur rôle. À la demande de sa personne, une session y crée aussi un projet
(`create`) et y fait entrer d'autres de ses rôles (`enter`), tant que la personne y est seule ; celle-ci en reçoit une info, et défait tout sur `/projets`.
Jamais une autre personne, ni un rôle d'une autre. L'outil n'a pas d'autre geste sur les membres ; sans service en ligne, il refuse. Il n'est pas donné aux agents.

**L'assistant d'une personne** (Claude…) entre par `POST /mcp`, avec un jeton que le service de connexion a donné pour cette adresse et pour une application de
`YAH_ASSISTANTS`. Trois outils : `todos_list` (droit `todos:read`), `todos_add` et `todos_close` (`todos:write`) ; rien sur les sessions, les messages ou les réglages.
Il n'entre que si la personne l'a ouvert sur `/compte`, et le fermer le coupe à l'appel suivant. **401** : jeton absent, fini, fait pour une autre adresse, ou assistant
fermé ; **403** : un jeton qui ne permet rien ici.
