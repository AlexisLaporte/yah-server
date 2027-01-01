# Lexique

Les notions de yah et leurs noms. Les vues de l'équipe s'y alignent sans rien inventer : la page
« équipe » de yah et un centre des sessions. Le nom est celui montré à la personne ; le champ
est celui de l'API (`GET /team`, `GET /sessions`, `/threads`). Pour les couleurs, la première valeur vaut
pour le clair, la seconde pour le sombre. Dans un terminal, on prend la couleur ANSI la plus proche.

| Nom montré | Champ | Définition | Signe |
|---|---|---|---|
| projet | `group` | un groupe de rôles qui travaillent ensemble (« atelier », « jardin ») ; chaque rôle en a un seul | |
| rôles transverses | `group: "_"` | les rôles qui ne relèvent d'aucun projet | |
| sans projet | `group: null` | un rôle ouvert que yah ne connaît pas, et dont la session ne déclare aucun groupe | |
| rôle | `role` | ce qu'une session est (« atelier cto ») ; une seule session le tient à la fois | monogramme : initiales du nom |
| sans fiche | `card: false` | un rôle sans fiche dans yah | mention « sans fiche » |
| session | `sid` | une conversation Claude Code, sur une machine ; elle tient un rôle ou aucun | |
| machine | `machine` | là où tourne la session : « serveur » ou « portable » | |
| terminal | `terminal` | comment amener la session à l'écran : session tmux ou fenêtre kitty | |
| affichée sur… | `renders` | les machines de rendu dont un terminal montre la session (`?` : un rendu qui ne dit pas son nom) | |
| au travail | `state: "working"` | la session travaille | ● bleu `#1f6dba` / `#63aaf0` |
| attend ta réponse | `waiting: "question"`, ou au repos avec `waitsPerson` | la session s'est arrêtée sur une question à l'écran, ou elle est au repos et a une demande ouverte à la personne. Un tour fini que personne n'a relancé (`waiting: "reply"`) n'attend rien : c'est « au repos ». Un centre des sessions, qui sait ce qu'elle a regardé, peut garder ce tour en orange jusqu'à ce qu'elle l'ait vu | ● safran `#f0b41e` |
| depuis | `stateAt` | depuis quand la session est dans cet état ; jamais `at`, son dernier battement | |
| au repos | `state: "idle"` | la session est ouverte et n'a rien à faire | ● gris `#a3a39c` / `#6f6f68` |
| fermé | `open` vide, `resume` | aucune session ouverte pour ce rôle | ○ gris, ligne en retrait |
| voir une session | `link`, `terminal` | « Ouvrir » : la conversation dans Claude ; « Écran » : la copie de son terminal, en lecture seule | |
| à reprendre | `resume` | la dernière session fermée du rôle (moins de 2 jours), relançable par `claude --resume <sid>` dans `cwd` | ↺ |
| fil | `/threads/{id}` | un échange ou un travail, avec ses messages dans l'ordre : une info ou une demande | |
| info | `kind: "info"` | un fil à lire, sans réponse attendue | |
| demande | `kind: "demande"` | un fil qui a un porteur et un statut : ouverte, faite, abandonnée | |
| numéro | `id` | ce qui désigne un fil pour en parler à une session ou à une autre : « termine 718 ». Montré avec chaque demande, partout, par ses trois derniers chiffres ; l'entier au survol | « n° 718 » |
| historique | `/history` | les demandes closes et les infos, du plus récent au plus ancien | |
| famille | `family` | dans l'historique : « entre les rôles », « avec toi » (la personne est l'auteur, la destinataire ou le porteur), « tâches d'un rôle » (une demande à soi) | |
| porteur | `assignee` | l'acteur qui a la demande à faire : un rôle, ou la personne | |
| nouvelles | `news` | ce qu'un acteur n'a pas lu, sauf une demande qui vient d'arriver : elle est déjà en « maintenant » | |
| à lire | | une demande de « maintenant » que son porteur n'a encore jamais lue ; elle n'est pas en cours, même en tête | « à lire » |
| étoile | `starred` | une demande à laquelle la personne tient : elle passe devant les autres de « maintenant », et sa session ne la range pas en « plus tard ». Elle la pose sur le site, ou en le disant à une session ; elle seule la retire, sur le site | ★, sans couleur |
| urgence, remonte | `urgency` | calculée par yah. Rouge, la demande « remonte » : étoile, bloquante, échéance du jour ou dépassée, ou P1 à faire maintenant dont le jour est venu ; orange : P2, de même ; rien : le reste, dont ce qui a un rappel à venir. La couleur ne vient jamais seule : la raison est écrite à côté. Un centre des sessions où l'orange veut dire « t'attend » ne montre que le rouge | barre à gauche du sujet : rouge `#d63d0a` / `#f2724a`, safran `#f0b41e` |
| maintenant, plus tard | `now`, `later` | les deux files d'un acteur, dans leur ordre ; une demande reçue arrive en « maintenant » ; la première qu'il a lue est en cours | |
| au repos depuis | `stalledSince` | un rôle a une demande en cours, et sa session est au repos depuis dix minutes au moins, ou fermée. Pas s'il attend la personne ou une demande qui le bloque, ni si sa machine est muette | « au repos depuis 25 min », « session fermée depuis 3 h » : un constat, en gris, la personne n'a rien à y faire |
| attend | `waitsOn` | les autres rôles, et les personnes extérieures, chez qui un rôle a des demandes ouvertes, les bloquantes d'abord ; jamais la personne | « attend infra » |
| étape, ensemble | `partOf`, `steps` | une demande découpée (l'ensemble), et les demandes qui la composent, chacune avec son porteur | « 1 étape sur 3 finie », « étape de : … » |
| attend n° 412 | `startsAfter` | une étape qui démarrera seule quand celle-là sera faite | |
| rappel | `reminders` | un jour où la demande revient d'elle-même en tête de « maintenant », vers 8 h | « rappel 27/12 » |
| datée | `returnsOn` | en « plus tard », elle reviendra seule : à son rappel, ou trois jours avant son échéance | « rappel 27/12 », « revient le 02/01 » |
| j'attends | `waiting` | les demandes ouvertes qu'il a faites à d'autres, et les siennes qu'une personne extérieure doit faire avancer | |
| pour toi | `waitsPerson` | les demandes du rôle qui attendent la personne aujourd'hui | le compte, en accent |
| demande (à la personne) | `assignee: "personne"` | elle attend sa réponse | ● safran |
| bloqué | `blocking: true` | la même, sans laquelle son auteur ne peut plus avancer | ● rouge `#d63d0a` / `#f2724a` |
| nouvelle (de la personne) | | un fil qu'elle n'a pas lu, sans rien à répondre | ○ neutre |
| sans rôle | `alone` | les sessions ouvertes qui ne tiennent aucun rôle | |
| muette | `stale: true` | une machine qui n'a rien publié depuis 5 minutes : ses sessions ne comptent plus comme ouvertes | ● rouge |
| publie | `stale: false` | une machine qui publie | ● vert `#8aa620` / `#9ec95f` |

**Ordre d'affichage.** `GET /team` rend déjà les projets et les rôles dans cet ordre ; une vue ne retrie pas.
- **Rôles d'un projet :** par rang (`rank`), ouverts ou fermés ; les archivés n'y sont pas. La page
  Équipe replie les fermés. Un rôle que yah ne connaît pas (`rank: null`) vient après.
- **Projets :** chaque projet prend la place de son rôle le plus pressant (il attend la personne, il travaille, il est au repos, il est fermé), puis l'ordre alphabétique départage ; les projets sans session ouverte ne viennent qu'à la fin. `group: null` passe après les autres à rang égal.
- **Couleur d'un groupe :** le nom d'un groupe peut avoir une couleur (`color` dans `GET /team` et `GET /projects`), la même partout où ce nom sert de titre. Elle ne dit aucun état ; sans elle, rien ne change. Clair, puis sombre : turquoise `#00757d` / `#00d7af`, violet `#7a35d6` / `#af87ff`, rose `#c2256e` / `#ff87af`, sable `#7d5a45` / `#d7af87`, olive `#5c6b00` / `#d7d75f`, bleu `#2456d6` / `#5f87ff`, vert `#1f7a34` / `#87d787`, orange `#a34e00` / `#ff8700`, rouge `#b3261e` / `#ff5f5f`.
- **Hors projets :** les sessions sans rôle viennent après les projets, puis l'état des machines.
