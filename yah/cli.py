"""Administration de yah, sur le serveur : `yah <commande>`, sous le propriétaire de la base.

Toutes les commandes lisent YAH_MIGRATION_DATABASE_URL (le propriétaire, /etc/yah/migration.env),
jamais l'URL du service ; `migrate` lit aussi YAH_APP_ROLE, le rôle à qui il ré-accorde ses droits.

  yah migrate                    applique les migrations manquantes
  yah migrate commun             les mêmes gestes sur la base du commun (service en ligne, host.py) : l'adresse et le rôle sont les siens
  yah account add <nom> <émetteur> <sub>   un compte du service en ligne, rattaché à cette identité ; écrit son numéro
  yah account close <numéro>     le ferme, et toutes ses connexions
  yah account list               les comptes
  yah machine add <nom>          crée la machine et écrit son jeton, une seule fois, sur stdout
  yah machine revoke <nom>       révoque son jeton (effet sous une minute)
  yah machine rotate <nom>       lui donne un nouveau jeton, l'ancien cesse dans la minute
  yah machine list               les machines et les agents, et l'état de leur jeton
  yah agent add <nom> <rôle>     crée un agent, qui ne tient que ce rôle et n'entre que par /mcp ; écrit son jeton, une
                                 seule fois. Se révoque comme une machine. En ligne : par la porte (door.py) seulement
  yah group reserve <g> <m>      réserve le groupe g à la machine m (textes, rôles, courrier)
  yah group release <g>          lève la réservation
  yah group list                 les groupes réservés
  yah pause on|off               pose ou lève la pause de la remise

Sans la base :

  yah check                      vérifie les réglages du service, sous son environnement : à lancer avant « migrate »
  yah password                   demande un mot de passe et écrit son empreinte (YAH_PASSWORD_HASH)
"""
import getpass
import os
import sys

import psycopg
from psycopg.rows import dict_row

from . import actors, commons, door, entry, post, settings
from . import delivery as remise
from .auth import new_token, token_digest
from .commons import signin
from .db import SPACE, migrate
from .host import places
from .oidc import Oidc
from .reservations import BROWSER
from .rules import GROUP, MACHINE, TRANSVERSE


def connect() -> psycopg.Connection:
    url = os.environ.get("YAH_MIGRATION_DATABASE_URL")
    if not url:
        sys.exit("YAH_MIGRATION_DATABASE_URL manque (le propriétaire de la base, /etc/yah/migration.env)")
    return psycopg.connect(url, row_factory=dict_row)


def account(conn, action: str, *given: str) -> None:
    with conn.transaction():
        if action == "list" and not given:
            for row in conn.execute("SELECT id, name, closed_at FROM accounts ORDER BY id"):
                print(f"{row['id']}\t{row['name']}\t{'fermé' if row['closed_at'] else 'ouvert'}")
        elif action == "add" and len(given) == 3 and all(one.strip() for one in given):
            name, issuer, sub = given
            number = conn.execute("INSERT INTO accounts (name) VALUES (%s) RETURNING id", (name,)).fetchone()["id"]
            conn.execute("INSERT INTO identities (issuer, sub, account_id) VALUES (%s, %s, %s)", (issuer, sub, number))
            print(number)
        elif action == "close" and len(given) == 1 and given[0].isdecimal():
            if not conn.execute("UPDATE accounts SET closed_at = coalesce(closed_at, now()) WHERE id = %s", given).rowcount:
                sys.exit(f"compte inconnu : {given[0]}")
            signin.leave_everywhere(conn, int(given[0]))
            print("compte fermé")
        else:
            sys.exit(__doc__)


def machine(conn, action: str, name: str | None, role_key: str | None = None) -> None:
    if action == "list":
        for row in conn.execute("SELECT name, revoked_at, role_key FROM machines ORDER BY name"):
            state = f"jeton révoqué le {row['revoked_at']:%d/%m/%Y}" if row["revoked_at"] else "jeton actif"
            print(f"{row['name']}\t{state}{f'\tagent, rôle « {row['role_key']} »' if row['role_key'] else ''}")
        return
    if not name or not MACHINE.fullmatch(name):
        sys.exit("nom de machine attendu : lettres, chiffres, « ._- »")
    if action == "add" and name == BROWSER:
        sys.exit(f"« {BROWSER} » est l'auteur des pages du navigateur, pas un nom de machine")
    with conn.transaction():
        if action == "add":
            token = new_token()
            conn.execute("INSERT INTO machines (name, token_sha256, role_key) VALUES (%s, %s, %s)", (name, token_digest(token), role_key))
            print(token)
        elif action == "rotate":
            if conn.execute("SELECT 1 FROM machine_keys WHERE machine = %s", (name,)).fetchone():
                sys.exit(f"« {name} » a une clé approuvée : elle n'entre plus par un jeton durable")
            token = new_token()
            done = conn.execute(
                "UPDATE machines SET token_sha256 = %s, revoked_at = NULL WHERE name = %s", (token_digest(token), name)
            ).rowcount
            if not done:
                sys.exit(f"machine inconnue : {name}")
            print(token)
        elif action == "revoke":
            if not conn.execute("UPDATE machines SET revoked_at = now() WHERE name = %s", (name,)).rowcount:
                sys.exit(f"machine inconnue : {name}")
        else:
            sys.exit(f"action inconnue : {action}")


def agent(conn, action: str, name: str | None, role: str | None) -> None:
    if action != "add":
        sys.exit(__doc__)
    row = actors.named(conn, role) if role else None
    if row is None or row["kind"] != "role" or row["status"] != "active":
        sys.exit(f"rôle actif attendu : {role!r}")
    machine(conn, "add", name, row["name_key"])


def group(conn, action: str, name: str | None, machine_name: str | None) -> None:
    if action == "list":
        for row in conn.execute("SELECT group_name, machine, at FROM group_reservations ORDER BY group_name"):
            print(f"{row['group_name']}\t{row['machine']}\tdepuis le {row['at']:%d/%m/%Y %H:%M}")
        return
    if not name or not GROUP.fullmatch(name) or name == TRANSVERSE:
        sys.exit(f"nom de groupe attendu : minuscules, chiffres, « _ » et « - » (pas « {TRANSVERSE} »)")
    with conn.transaction():
        if action == "reserve":
            if not machine_name or not conn.execute(
                    "SELECT 1 FROM machines WHERE name = %s AND revoked_at IS NULL", (machine_name,)).fetchone():
                sys.exit(f"machine active attendue : {machine_name!r} (yah machine list)")
            conn.execute(
                """INSERT INTO group_reservations (group_name, machine) VALUES (%s, %s)
                   ON CONFLICT (group_name) DO UPDATE SET machine = excluded.machine, at = now()""",
                (name, machine_name),
            )
            print(f"groupe « {name} » réservé à « {machine_name} »")
        elif action == "release":
            if not conn.execute("DELETE FROM group_reservations WHERE group_name = %s", (name,)).rowcount:
                sys.exit(f"groupe non réservé : {name}")
            print(f"réservation du groupe « {name} » levée")
        else:
            sys.exit(f"action inconnue : {action}")


def pause(conn, action: str) -> None:
    if action not in ("on", "off"):
        sys.exit(__doc__)
    with conn.transaction():
        remise.set_pause(conn, action == "on", "administration")
    print("remise en pause" if action == "on" else "pause levée")


def password() -> None:
    first = getpass.getpass("Mot de passe (12 caractères au moins) : ")
    if len(first) < 12:
        sys.exit("12 caractères au moins")
    if getpass.getpass("Encore une fois : ") != first:
        sys.exit("les deux saisies diffèrent")
    print(f"YAH_PASSWORD_HASH={entry.new_hash(first)}")


def check() -> None:
    """Une livraison mal réglée s'arrête ici, avant d'avoir touché à la base."""
    try:
        settings.check()
        if os.environ.get("YAH_SPACES"):
            Oidc.from_env()
            post.from_env()
            opened, wanted = places(os.environ["YAH_SPACES"], os.environ.get("YAH_COMMONS_DATABASE_URL", "")), door.from_env()
            door.check(wanted, [one.name for one in opened])
            return print(f"réglages complets, service en ligne : {len(opened)} espace(s){', une porte' if wanted else ''}")
        kind = type(entry.from_env()).__name__
    except RuntimeError as error:
        sys.exit(str(error))
    print(f"réglages complets, entrée : {'Cloudflare Access' if kind == 'ByAccess' else 'mot de passe'}")


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    if args == ["password"]:
        return password()
    if args == ["check"]:
        return check()
    with connect() as conn:
        if args in (["migrate"], ["migrate", "commun"]):
            app_role = os.environ.get("YAH_APP_ROLE")
            if not app_role:
                sys.exit("YAH_APP_ROLE manque (le rôle applicatif du service)")
            for name in migrate(conn, app_role, commons.SCHEMA if len(args) == 2 else SPACE):
                print(f"appliquée : {name}")
            print(f"droits de « {app_role} » ré-accordés")
        elif args[0] == "account" and len(args) >= 2:
            account(conn, *args[1:])
        elif args[0] == "agent" and os.environ.get("YAH_SPACES") and not os.environ.get("YAH_DOOR"):
            sys.exit("service en ligne sans porte (YAH_DOOR) : le jeton durable d'un agent n'ouvrirait rien")
        elif args[0] == "machine" and os.environ.get("YAH_SPACES") and args[1:2] in (["add"], ["rotate"]) and not door.is_further(conn.info.dbname):
            sys.exit("service en ligne : aucun jeton durable, une machine s'y inscrit par sa clé ; retirer celui d'une machine de la porte : « machine revoke »")
        elif args[0] == "machine" and len(args) >= 2:
            machine(conn, args[1], args[2] if len(args) > 2 else None)
        elif args[0] == "agent" and len(args) == 4:
            agent(conn, *args[1:])
        elif args[0] == "group" and len(args) >= 2:
            group(conn, args[1], args[2] if len(args) > 2 else None, args[3] if len(args) > 3 else None)
        elif args[0] == "pause" and len(args) == 2:
            pause(conn, args[1])
        else:
            sys.exit(__doc__)
