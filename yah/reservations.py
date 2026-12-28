"""Les groupes réservés à une machine.

Un groupe réservé n'est écrit, et ses rôles n'agissent, que depuis sa machine : la page
d'édition (machine « navigateur », une personne connectée par Access) garde la main sur ses
textes. Le courrier adressé à un de ses rôles ne va qu'à une session de cette machine ; une
session d'une autre machine qui se dit de ce rôle est ignorée. La réservation se pose et se lève
par `yah group` sur le serveur, sous le propriétaire de la base ; le service ne fait que la lire.
"""
from fastapi import HTTPException

from .rules import key

BROWSER = "navigateur"


def all_(conn) -> dict[str, str]:
    return {row["group_name"]: row["machine"]
            for row in conn.execute("SELECT group_name, machine FROM group_reservations").fetchall()}


def group_machine(conn, group: str) -> str | None:
    row = conn.execute("SELECT machine FROM group_reservations WHERE group_name = %s", (group,)).fetchone()
    return row["machine"] if row else None


def reserved_roles(conn) -> dict[str, tuple[str, str]]:
    """Clé d'un nom, actuel ou ancien → (groupe réservé, machine), pour chaque rôle d'un groupe réservé, archivé ou
    non, avec ou sans fiche : se dire de son ancien nom ne contourne pas la réservation."""
    return {key(row["name"]): (row["group_name"], row["machine"]) for row in conn.execute(
        """SELECT named.name, r.group_name, r.machine FROM group_reservations r
           JOIN actors a ON a.group_name = r.group_name
           JOIN (SELECT name_key AS actor_key, name FROM actors
                 UNION SELECT actor_key, name FROM actor_names) named ON named.actor_key = a.name_key""").fetchall()}


def card_homes(conn) -> dict[str, str]:
    """Clé de rôle → le groupe où vit sa fiche."""
    rows = conn.execute(
        """SELECT name_key, group_name FROM (SELECT DISTINCT ON (group_name, name_key) group_name, name_key, deleted
                                             FROM documents WHERE kind = 'role'
                                             ORDER BY group_name, name_key, version DESC) live
           WHERE NOT deleted"""
    ).fetchall()
    return {row["name_key"]: row["group_name"] for row in rows}


def check_group(conn, group: str, machine: str) -> None:
    owner = group_machine(conn, group)
    if owner is not None and machine not in (owner, BROWSER):
        raise HTTPException(403, f"le groupe « {group} » est réservé à la machine « {owner} » : "
                                 "ses textes ne s'écrivent que depuis elle")


def check_role(conn, role: str, machine: str) -> None:
    """Rien ne se fait au nom d'un rôle réservé depuis une autre machine."""
    held = reserved_roles(conn).get(key(role))
    if held is not None and machine not in (held[1], BROWSER):
        raise HTTPException(403, f"le rôle « {role} » appartient au groupe « {held[0]} », réservé à la machine "
                                 f"« {held[1]} » : rien ne se fait en son nom depuis une autre machine")


def impostor(session: dict, machine: str, reserved: dict[str, tuple[str, str]]) -> bool:
    """Une session d'une autre machine qui se dit d'un rôle réservé."""
    held = reserved.get(key(session["role"])) if session.get("role") else None
    return held is not None and held[1] != machine
