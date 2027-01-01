"""Archiver un projet avec ses rôles, et le rouvrir avec ceux qu'on choisit, en une transaction.
Chaque rôle passe par actors.write et le projet par projects.write : mêmes
verrous, mêmes refus, même historique qu'un geste seul. Rien n'est supprimé.
"""
from dataclasses import dataclass

from fastapi import HTTPException

from . import actors, gestures, projects, threads
from .auth import Author
from .documents import check_version
from .locks import CHART, lock
from .rules import key


@dataclass(frozen=True)
class Plan:
    """Ce qu'archiver ce projet ferait, et ce qui l'empêche."""
    project: dict
    # Ses rôles actifs, chacun après ceux qui sont sous lui.
    roles: list[dict]
    # Les sessions encore ouvertes sous un de ses rôles, avec leur machine.
    sessions: list[dict]
    # Les rôles actifs d'un autre projet placés sous un des siens, ou qui interviennent dans une de ses équipes.
    outsiders: list[dict]
    # Les en-têtes des demandes ouvertes que ses rôles portent : elles seront abandonnées.
    demands: list[dict]

    @property
    def is_blocked(self) -> bool:
        return bool(self.sessions or self.outsiders)

    @property
    def stamp(self) -> str:
        """L'état que la page a montré : un oui ne vaut que pour lui."""
        return " ".join([str(self.project["version"]), *sorted(f"{row['name_key']}={row['version']}" for row in self.roles),
                         *(f"#{one['id']}" for one in self.demands)])


def plan(conn, name: str) -> Plan:
    project = projects.project_of(conn, name)
    if project["status"] != "active":
        raise HTTPException(409, f"le projet « {name} » est déjà archivé")
    chart = actors.chart(conn)
    roles = sorted(chart.of_group(name), key=lambda row: -chart.depth(row["name_key"]))
    opened = actors.open_sessions(conn)
    return Plan(project, roles, [one for row in reversed(roles) for one in opened.get(row["name_key"], [])],
                [one for row in roles for one in (*chart.under.get(row["name_key"], []), *chart.helping.get(row["name_key"], [])) if one["group_name"] != name],
                carried(conn, [row["name_key"] for row in roles]))


def why_kept(found: Plan) -> str | None:
    if found.sessions:
        names = ", ".join(sorted({one["role"] for one in found.sessions}))
        return f"des sessions sont encore actives ({names}) : les arrêter d'abord"
    if found.outsiders:
        names = ", ".join(row["name"] for row in found.outsiders)
        return f"des rôles d'autres projets sont sous un rôle de celui-ci ({names}) : leur donner d'abord un autre manager"
    return None


def carried(conn, role_keys: list[str]) -> list[dict]:
    """Les en-têtes des demandes ouvertes que portent ces rôles."""
    rows = threads.select(conn, "t.status = 'ouverte' AND t.assignee_key = ANY(%s)", (role_keys,), "t.id")
    return [threads.header(row) for row in rows]


def archive(conn, name: str, stamp: str, author: Author, who: gestures.Speaker) -> None:
    lock(conn, CHART)
    found = plan(conn, name)
    if found.stamp != stamp:
        raise HTTPException(412, "le projet a changé depuis que tu as ouvert cette page : relis, puis confirme")
    if kept := why_kept(found):
        raise HTTPException(409, kept)
    # Une intervention entre rôles du projet finit avec lui, sans empêcher de l'archiver.
    for row in found.roles:
        if row["helps"] is not None:
            actors.write(conn, row["name"], actors.Wish(name, row["manager_name"], "active", helps=None), author, row["version"])
    for row in plan(conn, name).roles:
        actors.write(conn, row["name"], actors.Wish(name, row["manager_name"], "archived"), author, row["version"])
    gestures.give_back(conn, who, [row["name_key"] for row in found.roles], "projet archivé")
    projects.write(conn, name, "archived", found.project["folder"], author, found.project["version"])


def groups(conn) -> list[dict]:
    """Les projets archivés, et combien de rôles chacun a."""
    return conn.execute("""SELECT p.*, (SELECT count(*) FROM actors a WHERE a.group_name = p.name) AS roles
                           FROM projects p WHERE p.status = 'archived' ORDER BY p.at DESC, p.name""").fetchall()


def agents(conn) -> list[dict]:
    """Ceux archivés seuls : leur groupe est encore actif."""
    return conn.execute("""SELECT a.* FROM actors a LEFT JOIN projects p ON p.name = a.group_name
                           WHERE a.kind = 'role' AND a.status = 'archived' AND p.status IS DISTINCT FROM 'archived'
                           ORDER BY a.at DESC, a.name_key""").fetchall()


def archived_roles(conn, name: str) -> list[dict]:
    """Les rôles archivés du projet ; `is_together` : archivés du même geste que lui."""
    return conn.execute(
        """SELECT a.*, m.name AS manager_name, a.at = p.at AS is_together
           FROM actors a JOIN projects p ON p.name = a.group_name LEFT JOIN actors m ON m.name_key = a.manager_key
           WHERE a.group_name = %s AND a.status = 'archived' ORDER BY a.rank, a.name_key""", (name,)).fetchall()


def reopen(conn, name: str, version: int, chosen: set[str], author: Author) -> None:
    """Rouvre le projet, puis les rôles choisis, chaque manager avant ceux qui sont sous lui."""
    lock(conn, CHART)
    project = projects.project_of(conn, name)
    check_version(version, project["version"])
    if project["status"] != "archived":
        raise HTTPException(409, f"le projet « {name} » est déjà actif")
    waiting = {row["name_key"]: row for row in archived_roles(conn, name) if key(row["name"]) in {key(one) for one in chosen}}
    projects.write(conn, name, "active", project["folder"], author, version)
    while waiting:
        ready = [row for row in waiting.values() if row["manager_key"] not in waiting]
        for row in ready:
            if row["manager_key"] is not None and actors.get(conn, row["manager_key"])["status"] != "active":
                raise HTTPException(409, f"le manager de « {row['name']} » est « {row['manager_name']} », archivé : rouvre-le "
                                         f"aussi, ou rouvre « {row['name']} » plus tard depuis sa page, sous un autre manager")
            actors.write(conn, row["name"], actors.Wish(name, row["manager_name"], "active"), author, row["version"])
            del waiting[row["name_key"]]
