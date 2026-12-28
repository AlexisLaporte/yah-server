"""Administration de yah, sur le serveur : `yah <commande>`, sous le propriétaire de la base.

Toutes les commandes lisent YAH_MIGRATION_DATABASE_URL (le propriétaire, /etc/yah/migration.env),
jamais l'URL du service ; `migrate` lit aussi YAH_APP_ROLE, le rôle à qui il ré-accorde ses droits.

  yah migrate                    applique les migrations manquantes
  yah machine add <nom>          crée la machine et écrit son jeton, une seule fois, sur stdout
  yah machine revoke <nom>       révoque son jeton (effet sous une minute)
  yah machine rotate <nom>       lui donne un nouveau jeton, l'ancien cesse dans la minute
  yah machine list               les machines et les agents, et l'état de leur jeton
  yah agent add <nom> <rôle>     crée un agent, qui ne tient que ce rôle et n'entre que par /mcp ; écrit son jeton, une
                                 seule fois. Se révoque et se renouvelle comme une machine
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

from . import delivery as remise
from . import actors, entry, settings
from .auth import new_token, token_digest
from .db import migrate
from .reservations import BROWSER
from .rules import GROUP, MACHINE, TRANSVERSE


def connect() -> psycopg.Connection:
    url = os.environ.get("YAH_MIGRATION_DATABASE_URL")
    if not url:
        sys.exit("YAH_MIGRATION_DATABASE_URL manque (le propriétaire de la base, /etc/yah/migration.env)")
    return psycopg.connect(url, row_factory=dict_row)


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
        if args[0] == "migrate":
            app_role = os.environ.get("YAH_APP_ROLE")
            if not app_role:
                sys.exit("YAH_APP_ROLE manque (le rôle applicatif du service)")
            for name in migrate(conn, app_role):
                print(f"appliquée : {name}")
            print(f"droits de « {app_role} » ré-accordés")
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
