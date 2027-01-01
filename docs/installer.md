# Installer yah

Il faut une machine toujours allumée, joignable de toutes les autres, avec Docker et un nom en https.

## 1. La base et les réglages

```sh
cp .env.example .env            # trois mots de passe : openssl rand -hex 24
cp .env.yah.example .env.yah    # l'adresse, le dossier des projets, le fuseau, l'entrée
chmod 600 .env .env.yah
```

`YAH_WORKSPACE_ROOT` est le dossier où vivent tes projets. Il est le même sur chaque machine : yah refuse un
dossier de travail ailleurs, parce que le client y écrit.

## 2. L'entrée

Une seule des deux ; yah ne démarre pas sans, ni avec les deux.

**Un mot de passe.** `docker compose run --rm --no-deps admin password` le demande et écrit la ligne à mettre dans
`.env.yah`. Une connexion dure sept jours ; changer le mot de passe les ferme toutes. Dix essais
par minute et par adresse, celle que transmet le relais (`X-Forwarded-For`) ; yah ne croit que
celui de sa machine (`FORWARDED_ALLOW_IPS`, dans `compose.yaml`). Un relais ailleurs : y mettre son adresse, elle seule.
Le jeton de chaque machine est alors sa seule garde : yah doit être servi en https.

**Cloudflare Access.** Il garde tout yah, sauf `/health`, devant le jeton de machine, et reconnaît la personne à son
adresse. Il faut une application Access, une règle pour ton adresse, et un jeton de service par machine.

## 3. Démarrer

```sh
docker compose up -d
curl http://127.0.0.1:5010/health    # {"status":"ok",…}
```

Chaque démarrage passe les migrations. yah n'écoute que sur la machine : un relais le sert en https, par exemple avec
Caddy :

```
yah.exemple.org {
    request_body {
        max_size 16MB
    }
    reverse_proxy 127.0.0.1:5010
}
```

## 4. Une machine

```sh
docker compose run --rm admin machine add portable    # son jeton, affiché une seule fois
```

Le jeton se range sur la machine, dans la configuration du client (yah-client). `machine rotate` le remplace,
`machine revoke` le coupe en moins d'une minute.

## 5. Administrer

```sh
docker compose run --rm admin machine list
docker compose run --rm admin group reserve <groupe> <machine>   # ses textes et ses rôles ne s'écrivent que de là
docker compose run --rm admin group release <groupe>
docker compose run --rm admin group list
docker compose run --rm admin pause on                           # plus rien n'est remis aux sessions ; off pour reprendre
```

## 6. Les deux rôles de la base

Le service ne tourne pas sous le propriétaire de ses tables. Le **propriétaire** ne sert qu'aux migrations et à
l'administration (`YAH_MIGRATION_DATABASE_URL`, `YAH_APP_ROLE`). Le **rôle applicatif** (`YAH_DATABASE_URL`) ne fait que
lire et écrire des lignes, avec les droits table par table de `yah/grants.py`, ré-accordés à chaque migration. Au
démarrage, yah refuse un rôle trop puissant ou une base en retard sur ses migrations. `/health` prouve la base et les
droits exacts : 503 sinon.

## 7. Les notifications

En option, pour le service en ligne : le récapitulatif par e-mail, cinq réglages qui vont ensemble (`yah/post.py`). `yah check` refuse un réglage à moitié.

En option : `YAH_VAPID_PRIVATE_KEY`, une clé privée P-256 en base64url (`docs/pages.md`). Sans elle, rien ne part.

## Sauvegarder

```sh
docker compose exec db pg_dump -U yah_owner yah > yah.sql
```
