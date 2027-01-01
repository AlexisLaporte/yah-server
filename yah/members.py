"""Qui, d'un autre compte, est dans quel groupe, et à quelle place (humans.py) : la lecture seule, sans rien connaître des demandes."""
import datetime
from dataclasses import dataclass

from . import settings

# Intervenant : il lit, écrit, et reçoit des tâches. Observateur : il lit, et rien d'autre. Chaque place a sa table.
WORKER, OBSERVER = "intervenant", "observateur"
TABLES = {WORKER: "humans", OBSERVER: "observers"}


@dataclass(frozen=True)
class Member:
    """Un humain dans un groupe, à quelle place, et depuis quand ; ou devant une seule tâche (`task`), sans groupe."""
    actor_key: str
    name: str
    group: str
    account: int
    link: int
    since: int
    place: str
    added_at: datetime.datetime
    task: int | None = None

    @property
    def is_worker(self) -> bool:
        return self.place == WORKER


def entries() -> str:
    """Les entrées en cours. Qui intervient n'est pas aussi observateur, quoi qu'en dise l'autre table."""
    found = f"""SELECT h.*, '{WORKER}' AS place FROM humans h WHERE h.left_at IS NULL"""
    if settings.has_places():
        found += f""" UNION ALL SELECT o.*, '{OBSERVER}' FROM observers o WHERE o.left_at IS NULL
                      AND NOT EXISTS (SELECT 1 FROM humans h WHERE h.actor_key = o.actor_key AND h.group_name = o.group_name AND h.left_at IS NULL)"""
    return f"""SELECT h.*, a.name FROM ({found}) h JOIN actors a ON a.name_key = h.actor_key JOIN projects p ON p.name = h.group_name
               WHERE a.status = 'active' AND p.status = 'active'"""


def member(row: dict) -> Member:
    return Member(row["actor_key"], row["name"], row["group_name"], row["account"], row["link"], row["since"], row["place"], row["added_at"])


def members(conn) -> list[Member]:
    return [member(row) for row in conn.execute(f"{entries()} ORDER BY h.group_name, a.name").fetchall()]


def arrivals(conn, group: str) -> list[dict]:
    """Les humains d'un groupe, avec leur compte, leur place et le jour de leur entrée."""
    return conn.execute(f"SELECT m.name, m.account, m.added_at, m.place FROM ({entries()}) m WHERE m.group_name = %s ORDER BY m.name", (group,)).fetchall()


def of(conn, account: int, link: int) -> list[Member]:
    """Les groupes de ce compte, par ce lien et aucun autre."""
    return [member(row) for row in conn.execute(f"{entries()} AND h.account = %s AND h.link = %s ORDER BY h.group_name", (account, link)).fetchall()]


def names_in(conn, group: str | None) -> list[str]:
    """Tous ceux qui lisent ce groupe."""
    return [one.name for one in members(conn) if one.group == group]


def workers_in(conn, group: str) -> list[str]:
    """Ceux à qui une tâche s'y confie."""
    return [one.name for one in members(conn) if one.group == group and one.is_worker]


# ---------- Une tâche ouverte seule (alone.py) ----------

# Close, elle se relit encore ce temps-là.
CLOSED_DAYS = 30


def alone(conn, account: int, link: int) -> list[Member]:
    """Les tâches ouvertes seules à ce compte, par ce lien et aucun autre."""
    if not settings.has_places():
        return []
    return [Member(row["actor_key"], row["name"], "", row["account"], row["link"], row["since"], WORKER, row["added_at"], row["thread_id"]) for row in conn.execute(
        """SELECT g.*, a.name FROM task_guests g JOIN actors a ON a.name_key = g.actor_key JOIN threads t ON t.id = g.thread_id
           WHERE g.left_at IS NULL AND a.status = 'active' AND g.account = %s AND g.link = %s
             AND (t.status = 'ouverte' OR t.closed_at > now() - make_interval(days => %s)) ORDER BY t.status = 'ouverte' DESC, g.thread_id DESC""", (account, link, CLOSED_DAYS)).fetchall()]


def guests_of(conn, number: int) -> list[Member]:
    """À qui cette tâche est ouverte seule."""
    if not settings.has_places():
        return []
    return [Member(row["actor_key"], row["name"], "", row["account"], row["link"], row["since"], WORKER, row["added_at"], number) for row in conn.execute(
        """SELECT g.*, a.name FROM task_guests g JOIN actors a ON a.name_key = g.actor_key WHERE g.left_at IS NULL AND a.status = 'active' AND g.thread_id = %s ORDER BY a.name""",
        (number,)).fetchall()]
