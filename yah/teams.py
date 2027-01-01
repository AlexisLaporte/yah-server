"""Les équipes (docs/modele.md) : un nom et un chef. Le chef se déclare sur l'équipe : le changer déplace tous ses rôles d'un geste.

Une équipe est faite des rôles dont son chef est le manager, et rangée sous l'équipe où lui-même se trouve ; l'organigramme (actors.Chart) ne connaît
que cela. Un rôle peut aussi intervenir dans une seconde équipe (`helps`) : le chef de celle-ci voit et range ses tâches comme celui de la sienne.
Sauf dans une équipe de métier (`is_craft`, dit à sa création et pour toujours) : elle réunit des rôles de plusieurs missions, et son chef, qui tient leur
façon de travailler, ne lit pas leurs tâches.
"""
import re

from fastapi import HTTPException

from . import actors
from .auth import Author
from .locks import CHART, lock
from .rules import is_short, key

# « jardin coo » dirige « jardin ».
CHIEF = re.compile(r"\s+(coo|cto|chef|chief|lead)$", re.IGNORECASE)


def every(conn) -> list[dict]:
    """Les équipes dont le chef est actif : leur nom, leur chef, le projet du chef."""
    return conn.execute("""SELECT t.id, t.name, t.lead_key, t.is_craft, a.name AS lead, a.group_name FROM teams t JOIN actors a ON a.name_key = t.lead_key
                           WHERE a.status = 'active' ORDER BY lower(t.name)""").fetchall()


def named(conn, name: str) -> dict:
    found = next((one for one in every(conn) if key(one["name"]) == key(name)), None)
    if found is None:
        raise HTTPException(422, f"équipe inconnue : « {name} » ; les équipes : {', '.join(one['name'] for one in every(conn)) or 'aucune'}")
    return found


def is_free(conn, name: str) -> bool:
    """Le nom d'une équipe dont le chef est archivé peut resservir : personne n'y est plus."""
    return all(key(one["name"]) != key(name) for one in every(conn))


def found_team(conn, name: str, lead_key: str, is_craft: bool = False) -> None:
    conn.execute("DELETE FROM teams t USING actors a WHERE a.name_key = t.lead_key AND a.status = 'archived' AND lower(t.name) = lower(%s)", (name,))
    conn.execute("INSERT INTO teams (name, lead_key, is_craft) VALUES (%s, %s, %s)", (name, lead_key, is_craft))
    touch(conn, lead_key)


def fill(conn) -> None:
    """Un rôle qui en a d'autres sous lui dirige une équipe, et la tête d'un projet aussi, même encore seule : elle prend le nom du projet, sinon celui
    de son chef, sans « coo » ni « cto »."""
    lock(conn, CHART)
    chart = actors.chart(conn)
    leading = {row["lead_key"] for row in conn.execute("SELECT lead_key FROM teams").fetchall()}
    groups = {row["group_name"] for row in chart.roles.values()} - {None, *(chart.roles[one]["group_name"] for one in leading & chart.roles.keys())}
    heads = {head for group in groups if (head := chart.lead_of(group)) and chart.roles[head]["group_name"] == group}
    for lead_key in sorted((chart.under.keys() | heads) - leading, key=lambda one: (chart.depth(one), one)):
        row = chart.roles[lead_key]
        group = row["group_name"]
        wanted = [*([group] if group and chart.lead_of(group) == lead_key else []), CHIEF.sub("", row["name"]), row["name"]]
        name = next((one for one in wanted if is_free(conn, one)), None)
        if name is None:
            name = next(one for n in range(2, 1000) if is_free(conn, one := f"{row['name']} {n}"))
        found_team(conn, name, lead_key)


def touch(conn, lead_key: str) -> None:
    """Ce que montrent d'eux le chef, ses rôles et ceux qui interviennent chez lui a changé."""
    conn.execute("""UPDATE actors SET seq = nextval('yah_seq') WHERE name_key = %(lead)s OR manager_key = %(lead)s
                    OR helps = (SELECT id FROM teams WHERE lead_key = %(lead)s)""", {"lead": lead_key})


def create(conn, name: str, lead: str, is_craft: bool = False) -> dict:
    """Une équipe encore vide, pour y ranger des rôles ensuite."""
    lock(conn, CHART)
    check_name(conn, name)
    row = leader(conn, lead)
    found_team(conn, name, row["name_key"], is_craft)
    return named(conn, name)


def rename(conn, name: str, wanted: str) -> dict:
    lock(conn, CHART)
    team = named(conn, name)
    if key(wanted) != key(team["name"]):
        check_name(conn, wanted)
    conn.execute("DELETE FROM teams t USING actors a WHERE a.name_key = t.lead_key AND a.status = 'archived' AND lower(t.name) = lower(%s)", (wanted,))
    conn.execute("UPDATE teams SET name = %s WHERE id = %s", (wanted, team["id"]))
    touch(conn, team["lead_key"])
    return named(conn, wanted)


def give_lead(conn, name: str, lead: str, author: Author) -> dict:
    """Un autre chef : il prend la place de l'ancien, qui devient l'un des siens. Chaque rôle déplacé garde son historique."""
    lock(conn, CHART)
    team = named(conn, name)
    chart = actors.chart(conn)
    old = chart.roles[team["lead_key"]]
    new = chart.named(lead)
    if new is not None and new["name_key"] == old["name_key"]:
        return team
    new = leader(conn, lead)
    if chart.is_under(old["name_key"], new["name_key"]):
        raise HTTPException(422, f"« {new['name']} » est déjà au-dessus de « {old['name']} » : il ne peut pas prendre une équipe sous lui")
    conn.execute("UPDATE teams SET lead_key = %s WHERE id = %s", (new["name_key"], team["id"]))
    members = [row for row in chart.under.get(old["name_key"], []) if row["name_key"] != new["name_key"]]
    for row, manager in ((new, old["manager_name"]), *((one, new["name"]) for one in members), (old, new["name"])):
        now = actors.get(conn, row["name_key"])
        # Il ne peut pas intervenir dans l'équipe qu'il dirige.
        helps = None if row is new and now["helps"] == team["id"] else actors.KEEP
        actors.put(conn, row["name"], actors.Wish(now["group_name"], manager, "active", helps=helps), author, now["version"])
    touch(conn, new["name_key"])
    return named(conn, name)


def leader(conn, name: str) -> dict:
    row = actors.role_of(conn, name)
    if row["status"] != "active":
        raise HTTPException(422, f"« {row['name']} » est archivé : il ne peut pas diriger une équipe")
    if row["leads"]:
        raise HTTPException(409, f"« {row['name']} » dirige déjà l'équipe « {row['leads']} »")
    return row


def check_name(conn, name: str) -> None:
    if not is_short(name):
        raise HTTPException(422, "nom d'équipe : 80 caractères au plus, lettres, chiffres, espace et « _.@- »")
    if not is_free(conn, name):
        raise HTTPException(409, f"une équipe s'appelle déjà « {name} »")
