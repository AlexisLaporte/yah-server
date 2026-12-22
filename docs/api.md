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
| `PUT /actors/{rôle}` `{"group", "manager", "status", "after"?}` | crée le rôle ou le change d'un coup : déplacer, ranger, archiver, rouvrir. L'état s'écrit en entier (422 s'il manque un champ, sauf `after`) ; rend l'acteur |
| `GET`, `PUT /actors/{rôle}/card` `{"body"}` | sa fiche, versionnée ; 404 sans fiche |

Un acteur : `{kind, name, group, manager, rank, status, manages, version, card, seq, author, at}`. `kind`
vaut `role` ou `person` (la personne, `personne`, que rien n'écrit) ; `group` est `null` pour un rôle
transverse ; `card` est la version de sa fiche, `null` sans fiche ; `author` porte `machine`, `role`,
`session` et `surface`.

- **Écrire** exige `If-Match: "<version>"`, ou `If-None-Match: *` pour créer : 412 si une autre a écrit
  entre-temps, 428 sans l'un ni l'autre. Toujours sous un `Yah-Role` (400 sinon), sauf le centre. Les
  mêmes règles valent pour tous les textes ci-dessous.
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
- Un rôle est unique par sa clé (minuscules, NFC) dans tout yah. Sa phrase est la ligne « Rôle : … » de sa fiche.

## Groupes (projets)

| Appel | Effet |
|---|---|
| `GET /projects?since=<seq>` | `{seq, projects: [...]}` : `{name, status, folder, version, brief, current, seq, author, at}` ; `brief` et `current` sont les versions des deux textes, `null` sans texte ; 304 si rien n'a changé |
| `GET /projects/{g}` (+ `/history`) | un groupe, avec son `ETag` ; ses versions |
| `PUT /projects/{g}` `{"status", "folder"}` | crée, archive ou rouvre un groupe, ou change son dossier de travail ; 409 pour archiver un groupe qui a des rôles actifs |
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
| `GET /threads?assignee=<nom>&closedSince=<ms>&closedUntil=<ms>` | les demandes closes d'un porteur, les plus récentes d'abord (500 au plus), avec `result` (null pour qui ne peut pas les lire). Remplacé par `GET /history`, retiré dès que plus aucune session ne l'appelle |
| `GET /threads/{id}` | un fil et ses messages, avec son `ETag` ; 404 pour qui n'a pas à le lire |
| `GET /actors/{nom}/views` | `{news, now, later, waiting}` : les en-têtes des quatre vues d'un acteur |
| `POST /threads/{id}/messages` `{"text"?, "choice"?, "upTo"?}` | ajoute un message ; `choice`, le rang d'une option, est la réponse du porteur : la demande est faite |
| `PATCH /threads/{id}` `{"queue", "after", "priority", "blocking", "due", "reminders", "ref", "owner", "assignee", "starred"}` | range, ordonne, passe à un autre, ou pose l'étoile ; sur `If-Match` |
| `POST /threads/{id}/close` `{"status": "faite"\|"abandonnee", "result", "upTo"?}` | clôt, avec son résultat ou sa raison ; sur `If-Match` |
| `POST /threads/{id}/reopen` `{"text"}` | rouvre une demande close, avec la raison ; elle repart en nouvelle chez son porteur |
| `POST /threads/{id}/read` `{"upTo"}` | l'accusé : lu jusqu'à ce message |

**Numéros.** Un fil porte le numéro de son premier message, et `{id}` est celui d'un fil ou de l'un de ses
messages. `task` est l'ancien numéro d'une tâche convertie, `null` ailleurs.

**Ouvrir** : `{"kind", "to", "subject", "text"?, "priority"?, "blocking"?, "due"?, "reminders"?, "ref"?, "owner"?, "options"?,
"about"?, "queue"?, "after"?}`. Une info n'a que `to`, `subject` et `text`.
- `to` : `{"actor": <nom>}`, `{"group": <g>}` ou `{"all": true}` (une info seulement). Une demande à un groupe va à
  son manager : le premier de ses rôles de tête, par rang, qui est manager, sinon le manager de cette tête. Une info à
  plusieurs va à chacun des acteurs actifs à cet instant ; seul son auteur y ajoute un message.
- `subject` : une ligne de 120 caractères au plus, lisible par toute machine. `text` : obligatoire, sauf à soi.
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

**Un en-tête** : `{id, seq, version, kind, subject, author, channel, to, assignee, status, queue, rank, starred, priority,
blocking, due, reminders, returnsOn, urgency, ref, owner, options, about, task, at, changedAt, closedAt, last {id, kind, author, channel, at},
readers [{actor, upTo, unread}]}`. **Un message** : `{id, kind, author, channel, machine, session, text, choice, detail,
at}` ; `kind` vaut `message`, ou le geste qu'il note : `passee`, `rangee` (par un autre que son porteur : `detail`
porte ce qui change parmi `queue`, `priority`, `due`, `reminders` ; l'étoile : `{starred}` ; un rappel venu à son jour, sans
auteur, canal `rappel` : `{queue, reminder}`, et son texte le dit en clair), `faite`, `abandonnee`,
`rouverte`. `version` ne change qu'avec l'état du fil ; un message ou une lecture ne lui donne qu'un nouveau `seq`.
`readers` liste les participants, et `unread` compte ce qu'un autre a écrit après `upTo`.

**Quand, et ce qui presse** (`yah/agenda.py`, dans le fuseau de l'installation). Un client affiche ces deux champs, il ne
les recalcule pas :
- `returnsOn` : le jour où la demande revient d'elle-même en tête de « maintenant », ou `null`. C'est son premier rappel ;
  sans rappel, si elle est en « plus tard », trois jours avant son échéance. Une demande en `later` est donc *datée* si
  `returnsOn` est rempli.
- `urgency` : `high` (étoile, bloquante, échéance du jour ou dépassée, ou P1 à faire maintenant), `medium` (P2 à faire
  maintenant) ou `low`. « À faire maintenant » : en `now`, ou pas encore rangée. Le jour de l'échéance, à minuit, le fil
  prend un nouveau `seq` sans changer de `version` : la relève suffit à garder une copie juste.

**Le jour venu**, à partir de 8 h (`yah/recall.py`, un passage par minute) : la demande passe en tête de « maintenant », derrière
celles qui ont une étoile, ses rappels atteints sont retirés, et un message `rangee` sans auteur la met en Nouvelles de son
porteur. Plusieurs rappels passés pendant un arrêt de yah ne donnent qu'une annonce. Une demande qui attend une personne
extérieure (`owner`) n'a pas de file : elle arrive seulement en Nouvelles, et son échéance seule ne la ramène pas.
Ranger en `later` une demande dont l'échéance est à trois jours ou moins, sans rappel : **422**, elle reviendrait aussitôt.

**Nouvelles** d'un acteur : les fils où il n'a pas lu le message d'un autre, et les demandes qu'il porte sans les avoir
rangées. Un message sur une demande déjà rangée la montre aussi en Nouvelles, sans la sortir de sa file ; la clôture
d'une demande y arrive chez son auteur. Une demande close ne reçoit plus de message : on la rouvre.

**Qui peut quoi.** Un manager agit partout où un rôle placé sous lui le peut, tous groupes confondus.
- **Lire un corps** : les participants (auteur, destinataires, porteurs successifs, qui y a écrit). Ce qui est adressé
  à la personne se lit de tout poste, pour son bandeau, mais pas d'un agent (`/mcp`). Les en-têtes se lisent de toute machine.
- **Écrire** : les participants. **Ranger, passer, clore** : le porteur. L'auteur peut seulement **retirer** sa demande
  (`abandonnee`), et en changer `priority`, `due`, `ref` et `blocking`. **Rouvrir** : l'auteur ou le porteur.
- Les rappels se posent comme on range : le porteur, ou un manager au-dessus de lui. La personne range, date et change la
  priorité de toute demande que porte un rôle, sur sa page (`POST /demande/{id}/quand`) ; le porteur l'apprend en Nouvelles.
- Passer (`assignee`, seul dans le `PATCH`) remet la demande en nouvelle chez son nouveau porteur, avec ses rappels.
- **L'étoile** (`starred`, seule dans le `PATCH`) : le porteur ou un manager au-dessus de lui la posent quand la personne le
  demande, jamais l'auteur ; le fil garde qui l'a posée, et l'accueil le dit si ce n'est pas elle. La demande vient en « maintenant », devant celles qui n'en ont pas ; un rang ne classe un fil que parmi
  ceux de sa sorte. Une session ne la retire pas (**403**), ni ne range la demande en « plus tard » (**409**) :
  la personne la retire sur le site (`POST /demande/{id}/etoile`). Elle n'entre pas dans le fil en la posant : ses messages
  ne vont pas dans sa boîte. Close, la demande garde son étoile.
- Une session agit au nom de son rôle : sans rôle, **409** (`role_required`, qui nomme `/role <nom>`) ; un rôle
  inconnu ou archivé, **409** (`role_unknown`). Un acteur archivé ne reçoit rien (409).

**La personne seule répond** à ce qu'elle porte : une session reçoit **403**. Ses canaux, écrits sur chaque message :
- `page` : la boîte `/boite`, derrière l'entrée de yah. C'est la seule preuve.
- `bandeau` : ce qu'elle tape dans le bandeau d'un poste, que le mod signale par `Yah-Channel: bandeau` (répondre, clore,
  rouvrir, lire ; jamais ranger ni dater, **403**). Il ne vaut la personne que **sur la machine où la demande est née**, et
  si aucune autre ne la lui a passée ; d'ailleurs, **403**, et la page répond. Limite connue et acceptée : côté mod, cette réponse ne naît
  que de sa saisie, jamais d'un outil ni d'un appel qu'une session peut faire ; côté serveur, rien ne le prouve
  au-delà de l'en-tête.
  **Une session qui a Bash peut lire le jeton et poser cet en-tête.**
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
seule la pose et la lève, sur `/boite` ou par `yah pause` sur le serveur ; aucune route ne l'admet d'un jeton de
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

**À confirmer par la personne** (archiver ou rouvrir un rôle, créer un groupe, créer le rôle d'une session qui n'en a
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
Rien ne lui est annoncé : il lit ses demandes (`task`).

## Sessions

| Appel | Effet |
|---|---|
| `PUT /machines/{m}/sessions` `{"sessions": [...], "mod": "0.67.0"}` | remplace la liste de la machine `m` (seulement avec le jeton de `m`) |
| `GET /sessions?since=<seq>` | les listes de toutes les machines, avec `published_at`, `stale`, `mod` et `open` pour chaque session ; 304 si rien n'a été publié |
| `GET /team` | l'équipe d'un coup (ci-dessous) ; pas de 304 |
| `GET /machines/{m}/screens` | `{watched: [sid]}` : les sessions de `m` dont la personne regarde l'écran en ce moment |
| `PUT /machines/{m}/screens/{sid}` `{text}` | la copie de cet écran, en texte brut (65 536 caractères au plus) ; 409 si personne ne la regarde |

**Les modèles de rôle** (`yah/models/*.md`) : ce qui revient d'un projet à l'autre pour
coo, cto, infra, ship et ui. `GET /models` les rend, `{models: [{name, line, body}]}`. Ils servent d'inspiration à qui
écrit ou complète une fiche : aucune fiche n'y est reliée, aucune session ne les reçoit d'office. Ils se changent par un
commit, et ne citent ni client, ni personne, ni serveur.

**La copie d'écran** (`yah/screens.py`) ne vit qu'en mémoire : ni base, ni journal, ni
sauvegarde. Elle s'efface 20 s après la fermeture de la page, qui s'arrête seule après 10 minutes. Aucune route ne la
rend à une machine, et rien ne va de la page vers le terminal. yah y masque les secrets de forme connue (jetons, clés
privées, mots de passe nommés) : un filet, pas une garantie.

**Version du mod.** Une publication peut donner `mod` : la version du mod sur le disque de la
machine (`plugin.json`). Chaque session peut donner la sienne, `mod` : celle qu'elle a chargée, plus
ancienne tant qu'elle n'a pas rechargé. La forme est `x.y.z` (1 à 4 chiffres chacun) ; un champ absent
ou `null` signale un mod plus ancien. Les deux reviennent tels quels dans `GET /sessions`, et celle de la
machine dans `machines` de `GET /team`. Le mod en déduit la dernière version connue : la plus haute que
publient les machines.

Une session : `sid`, `role`, `name`, `group`, `state` (`working`, `waiting`, `idle`), `waiting`
(`question`, `reply` ou null), `closedAt`, `at`, `typedAt`, `stateAt` (facultatif : depuis quand elle est dans son état, en ms ;
en attente, l'heure de sa question ou de la fin du tour attendu, sinon le début du dernier tour ou sa
fin), `renders` (facultatif : les machines de rendu qui l'affichent, 8 au plus ; le `YAH_RENDU` de chaque
client tmux attaché, `?` pour un client qui ne le dit pas ; hors tmux, sa propre machine ; liste vide,
affichée nulle part), `link` (facultatif : la conversation dans Claude, `https://claude.ai/code/session_…`). Pour la rejoindre ou la reprendre
(page « équipe »), facultatifs : `cwd` (son dossier de travail, chemin
absolu, 1 024 caractères au plus, sans caractère de contrôle) et `terminal`, l'une de deux formes
seulement : `{"kind": "tmux", "session": "<nom>"}` (1 à 120 caractères) ou
`{"kind": "kitty", "listen": "<KITTY_LISTEN_ON>", "window": <entier ≥ 1>}` (`listen` : « unix:… » ou
« tcp:… », 1 à 250 caractères imprimables après le préfixe ; un identifiant de fenêtre n'est unique que
dans son instance de kitty). Rien d'autre : 422. Comme toute la liste, ils sont
lisibles par toutes les machines. Le mod garde dans sa liste au moins la dernière session fermée
de chaque rôle, avec `closedAt` et `cwd` : c'est elle qu'on propose de reprendre. Une session est **ouverte** si `closedAt` est vide et que sa machine a publié
depuis moins de 5 minutes : le mod republie au moins toutes les 2 minutes.

**L'équipe** (`GET /team`, `yah/team.py`) se déduit de ce que yah tient déjà :

```json
{"groups": [{"group": "atelier", "roles": [{
    "role": "atelier cto", "group": "atelier", "rank": 2048, "version": 4, "card": true,
    "open": [{"machine": "serveur", "sid": "…", "state": "working", "terminal": {"kind": "tmux", "session": "atelier cto"}, "cwd": "/data/atelier", "renders": ["portable"], "…": "…"}],
    "resume": null,
    "now": {"id": 57015, "subject": "Coder les fils", "starred": true, "priority": "P1", "blocking": false,
            "due": null, "urgency": "high", "changedAt": 1797900000000},
    "urgent": {"count": 2, "first": {"id": 57015, "subject": "Coder les fils", "…": "…"}},
    "stalledSince": null,
    "counts": {"news": 1, "now": 3, "later": 2, "waiting": 1},
    "waitsPerson": {"open": 1, "blocking": 0}}]}],
 "alone": {"open": [], "waitsPerson": {"open": 0, "blocking": 0}},
 "machines": [{"machine": "serveur", "published_at": 1797804765084, "stale": false, "mod": "0.67.0"}]}
```

- Les rôles sont les rôles actifs, par rang, avec ou sans fiche (`card`). S'y ajoutent ceux qu'une session
  ouverte fait apparaître sans que yah les connaisse : rangés dans le groupe qu'elle déclare, sinon dans un groupe `null`, en dernier, avec `rank` et `version` à `null`.
- `version` est celle du rôle, pour `PUT /actors/{rôle}`.
- Un rôle archivé n'y est pas ; une session ouverte à son nom, ou ce qu'il attend encore de la personne, passent dans `alone`.
- `open` donne chaque session ouverte du rôle, toutes ses données plus `machine`.
- `resume` n'est rempli que si aucune session n'est ouverte : c'est la session fermée la plus
  récente du rôle, toutes machines confondues (`machine`, `sid`, `cwd`, `closedAt`).
- `now` est la demande en cours du rôle, la première de sa file « maintenant », ou `null` ; `counts`, le nombre de fils
  dans chacune de ses quatre vues ; `waitsPerson`, ses demandes ouvertes à la personne, et combien le bloquent.
- `urgent` : ce que le rôle a à faire d'abord (`urgency: "high"`), en nombre, et la plus pressante dans `first` (mêmes
  champs que `now`, ou `null`) : l'étoile, puis ce qui bloque, puis l'échéance atteinte, puis les P1.
- `stalledSince` : depuis quand cette demande est à l'arrêt (lexique), ou `null`. Session fermée : sa fermeture, ou à
  défaut le dernier changement de la demande.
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
