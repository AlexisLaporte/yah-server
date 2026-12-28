"""L'équipe de la personne : ses groupes, leurs rôles, et pour chaque rôle où il tourne, sa demande en
cours, ce qu'il attend de la personne, et sinon la dernière session fermée qu'on peut reprendre.

Tout se déduit de ce que yah tient déjà : les rôles actifs et leur rang (actors.py), les listes de sessions
publiées par les machines et les fils (threads.py). Lu par les machines (GET /team) et par la personne (/equipe).
"""
import time

from . import actors, reservations, threads
from .names import Names, former
from .preferences import current
from .routes.sessions import snapshots
from .rules import PERSON, key

RESUME = ("sid", "cwd", "closedAt")


def no_threads() -> dict:
    return {**threads.NOTHING, "counts": {"news": 0, "now": 0, "later": 0, "waiting": 0}, "waitsPerson": {"open": 0, "blocking": 0}, "held": 0}


class Roster:
    """Les rôles par clé : les rôles actifs, puis ceux qu'une session ouverte fait apparaître (rangés dans
    le groupe qu'elle déclare, sinon nulle part)."""

    def __init__(self, active: list[dict], cards: set[str], known: Names):
        self.known = known
        bosses = {row["name_key"]: row["name"] for row in active}
        self.roles = {row["name_key"]: self.entry(row["name"], actors.home_of(row), row["rank"], row["version"],
                                                  row["name_key"] in cards, former(row), bosses.get(row["manager_key"])) for row in active}

    @staticmethod
    def entry(name: str, group: str | None, rank: int | None = None, version: int | None = None,
              has_card: bool = False, old: list[str] | None = None, manager: str | None = None) -> dict:
        return {"role": name, "formerNames": old or [], "group": group, "manager": manager, "rank": rank, "version": version, "card": has_card,
                "open": [], "resume": None, "stalledSince": None, "waitsOn": [], **no_threads()}

    def get(self, name: str, group: str | None = None) -> dict:
        return self.roles.setdefault(self.known.key(name), self.entry(name, group))


def activity(session: dict) -> str:
    """Au travail, à une question, ou au repos. Un tour fini que personne n'a relancé (`waiting: "reply"`)
    n'attend rien : ce qu'une session veut de la personne est une question, à l'écran ou dans sa boîte."""
    if session["state"] == "waiting" and session.get("waiting") == "reply":
        return "idle"
    return session["state"]


def since(session: dict) -> int:
    """Depuis quand elle est dans cet état ; `at` est son dernier battement, pas son dernier geste."""
    return session.get("stateAt") or max(session.get("at") or 0, session.get("typedAt") or 0)


def role_state(role: dict) -> str | None:
    """L'état d'un rôle ouvert, None s'il est fermé : à une question, au travail, arrêté sur une demande à la
    personne, au repos."""
    states = set(map(activity, role["open"]))
    if not states:
        return None
    if "waiting" in states or "working" in states:
        return "waiting" if "waiting" in states else "working"
    return "waiting" if role["waitsPerson"]["open"] else "idle"


def state_since(role: dict) -> int | None:
    """Depuis quand il est dans cet état ; fermé, depuis quand il l'est, s'il a tourné ces deux derniers jours."""
    if role["open"]:
        return max(map(since, role["open"]))
    return role["resume"] and role["resume"]["closedAt"]


def stalled_since(role: dict, at: int, unsure: set[str]) -> int | None:
    """Depuis quand sa demande en cours n'avance plus : sa session est au repos depuis assez longtemps (preferences.py),
    ou fermée (sans date connue, le dernier changement de la demande). None si elle avance, s'il attend la
    personne ou une demande qui le bloque, ou si sa machine est muette (`unsure`) : on ne sait plus ce qu'il fait."""
    if role["now"] is None or role["held"] or key(role["role"]) in unsure:
        return None
    if not role["open"]:
        return role["resume"]["closedAt"] if role["resume"] else role["now"]["changedAt"]
    last = max(map(since, role["open"]))
    return last if role_state(role) == "idle" and at - last >= current().restMinutes * 60_000 else None


def urgency(role: dict) -> int:
    """Ce qui attend la personne, au travail, au repos, fermé (docs/lexique.md) : un groupe prend la
    place de son rôle le plus pressant. Dans un groupe, les rôles suivent leur rang."""
    state = role_state(role)
    if role["waitsPerson"]["open"] or state == "waiting":
        return 0
    if state == "working":
        return 1
    return 2 if role["open"] else 3


def team(conn) -> dict:
    machines, known = snapshots(conn), Names(conn)
    roster = Roster(list(actors.chart(conn).roles.values()), set(reservations.card_homes(conn)), known)
    alone = {"open": [], "waitsPerson": no_threads()["waitsPerson"]}
    # Un rôle archivé n'est pas dans l'équipe : une session ouverte à son nom, ou ce qu'il attend encore
    # de la personne, se montrent sans rôle, pour ne pas disparaître.
    archived = {row["name_key"] for row in conn.execute(
        "SELECT name_key FROM actors WHERE status = 'archived'").fetchall()}
    # Une session d'une autre machine qui se dit d'un rôle réservé n'est ni montrée ni proposée à
    # la reprise, comme elle ne reçoit ni courrier ni tâches de ce rôle.
    reserved = reservations.reserved_roles(conn)
    sessions = [(m["machine"], one) for m in machines for one in m["sessions"]
                if not reservations.impostor(one, m["machine"], reserved)]
    for machine, one in sessions:
        if one["open"]:
            where = alone if not one.get("role") or known.key(one["role"]) in archived else roster.get(one["role"], one.get("group"))
            where["open"].append({**one, "machine": machine})
    for actor_key, counted in threads.tally(conn).items():
        if actor_key in roster.roles:
            roster.roles[actor_key].update(counted)
        elif actor_key != PERSON:
            for one in ("open", "blocking"):
                alone["waitsPerson"][one] += counted["waitsPerson"][one]
    for actor_key, names in threads.awaited(conn).items():
        if actor_key in roster.roles:
            roster.roles[actor_key]["waitsOn"] = names
    for machine, one in sessions:
        found = roster.roles.get(known.key(one["role"])) if one.get("role") else None
        if found and not found["open"] and not one["open"] and one.get("closedAt") \
                and (found["resume"] is None or one["closedAt"] > found["resume"]["closedAt"]):
            found["resume"] = {"machine": machine, **{k: one.get(k) for k in RESUME}, "resumable": one.get("resumable") is not False}
    at = int(time.time() * 1000)
    # Les rôles qu'une machine muette disait ouverts : elle ne les a pas dits fermés.
    mute = {m["machine"] for m in machines if m["stale"]}
    unsure = {key(one["role"]) for machine, one in sessions if machine in mute and one.get("role") and not one.get("closedAt")}
    by_group: dict[str | None, list[dict]] = {}
    for one in roster.roles.values():
        one["stalledSince"] = stalled_since(one, at, unsure)
        del one["held"]
        one["state"], one["since"] = role_state(one) or "closed", state_since(one)
        one["open"].sort(key=lambda s: s["machine"])
        by_group.setdefault(one["group"], []).append(one)
    # Les rôles sans rang (une session ouverte sous un nom que yah ne connaît pas) viennent après.
    groups = [{"group": group, "roles": sorted(
                  roles, key=lambda r: (r["rank"] is None, r["rank"] or 0, urgency(r), key(r["role"])))}
              for group, roles in by_group.items()]
    groups.sort(key=lambda g: (min(urgency(r) for r in g["roles"]), g["group"] is None, g["group"] or ""))
    return {"groups": groups, "alone": alone,
            "machines": [{k: m[k] for k in ("machine", "published_at", "stale", "mod")} for m in machines]}
