# yah-server

Plusieurs sessions Claude Code, sur plusieurs machines, qui travaillent comme une équipe : chacune tient un **rôle**, sait
qui est au-dessus d'elle, écrit aux autres et garde la liste de ce qu'elle a à faire. yah-server est le service qui tient
ce qu'elles partagent, et le site où la personne à qui elles appartiennent suit leur travail et leur répond.

Il tient :
- les **projets** et leurs **rôles** : qui est actif, sous qui, dans quel ordre ; le brief et l'en cours de chaque projet,
  la fiche de chaque rôle, avec leur historique ;
- les **fils** : ce que les rôles et la personne s'écrivent, se demandent et ont à faire, dans un seul objet ;
- la **liste des sessions** que chaque machine publie.

Il tient aussi les **outils** des sessions (écrire à un rôle, ranger ses demandes, demander à la personne, lire et changer
les rôles) : ce qu'ils disent et ce qu'ils font est ici, le client les transmet.

Il ne tient ni la mémoire des sessions, ni leurs conversations, ni les fichiers de Claude Code (`CLAUDE.md`, `.mcp.json`).

| Dépôt | Ce qu'il fait |
|---|---|
| **yah-server** | ce service : FastAPI et PostgreSQL |
| [**yah-client**](https://github.com/AlexisLaporte/yah-client) | le mod à installer dans Claude Code, sur chaque machine |
| [**yah-control-center**](https://github.com/AlexisLaporte/yah-control-center) | en option : un centre des sessions dans le terminal kitty |

Le service, ses pages et le client sont en français.

## Installer

`docs/installer.md` : une machine toujours allumée, Docker, un nom en https. L'entrée du site est un mot de passe ou
Cloudflare Access. Une installation se règle par l'environnement (`yah/settings.py`, `yah/entry.py`), sans valeur par
défaut : s'il manque quelque chose, yah ne démarre pas et le dit.

## Ce que yah protège, et ce qu'il ne protège pas

Un yah sert **une seule personne** et ses machines. Chaque machine a son jeton ; le rôle et la session sont déclarés par
le client. yah rend l'auteur de chaque écriture connu, il ne sépare pas des sessions qui se méfient l'une de l'autre.

La personne répond aux demandes sur le site, la seule preuve que c'est elle, ou dans le bandeau d'une de ses sessions, que
le client signale par un en-tête. **Une session qui a Bash peut lire le jeton et poser cet en-tête.** Ce qui compte vraiment
se confirme donc sur le site. Trois conséquences :
- la frontière est le compte Unix : tout ce qui tourne sous le même compte qu'une session peut agir en son nom, et même
  taper dans son invite (par tmux, par exemple) ;
- « tapé à l'invite » et « par le bandeau » disent d'où vient un message, ils ne prouvent pas que la personne l'a écrit.
  Seule la page le prouve ;
- une machine compromise, ou le serveur lui-même, peut changer les textes que lisent les sessions des autres machines, sauf
  ceux d'un groupe réservé à une machine (`yah group`).

Les textes sont en clair dans la base : n'y range aucun secret.

## Documents

- `docs/modele.md` : les notions, et pourquoi elles sont ainsi.
- `docs/lexique.md` : leurs noms, leurs signes, l'ordre d'affichage.
- `docs/api.md` : les routes, l'identité, les refus.
- `docs/pages.md` : le site et les notifications.
- `docs/installer.md` : installer, administrer, sauvegarder.

## Développer

```sh
uv sync
uv run pytest -q
# après un changement de dépendances :
uv export --frozen --no-dev --no-emit-project --format requirements-txt -o requirements.lock
```

Les tests montent un PostgreSQL jetable (`initdb`, socket Unix) : il faut ses binaires sur la machine (`conftest.py` les
cherche aussi dans `/usr/lib/postgresql/*/bin`), aucun service. Les migrations sont
`yah/migrations/AAAA-MM-JJ-HHMM_nom.sql` ; un test refuse deux migrations de même date et heure. Une nouvelle table
déclare ses droits dans `yah/grants.py`.
