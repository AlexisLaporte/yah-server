"""Un groupe tel que l'application le montre (routes/group_api.py) : ses deux textes, sa couleur, son dossier, qui le lit, et ce qu'on peut en changer maintenant.
Les règles sont celles des groupes (projects.py), des textes (texts.py) et de l'archivage (archiving.py)."""
from collections.abc import Iterable
from typing import Literal

from fastapi import HTTPException

from . import archiving, members, projects, settings, texts
from .agents import Card, version_of
from .auth import Author
from .documents import Text
from .moves import Speaker
from .rules import TRANSVERSE
from .site import Shown

Change = Literal["write", "color", "folder", "task", "archive", "reopen"]
Kind = Literal["brief", "current"]
# L'en cours est rangé en base sous son ancien genre, « chantier ».
KINDS: dict[str, str] = {"brief": "brief", "current": "chantier"}


class Reading(Shown):
    """Une autre personne qui lit ce groupe : ses textes, et ce qui s'y écrit depuis son entrée."""
    name: str
    place: str


class Leaving(Shown):
    """Ce qu'archiver le groupe ferait ; `stamp` se rend avec l'accord, qui ne vaut que pour ce qui était montré."""
    stamp: str
    roles: list[str]
    # Les tâches ouvertes que ses rôles portent : elles seront abandonnées.
    tasks: int


class ArchivedRole(Shown):
    name: str
    # Archivé du même geste que le groupe.
    isTogether: bool


class Group(Shown):
    name: str
    isActive: bool
    # Sa version à lui, à rendre avec un changement de dossier ou une réouverture ; celle d'un texte est dans ce texte.
    version: int
    color: str | None
    colors: list[str]
    folder: str | None
    # None : pas encore écrit ; l'écrire se fait alors sur la version 0.
    brief: Card | None
    current: Card | None
    people: list[Reading]
    archive: Leaving | None
    # Pourquoi il ne s'archive pas maintenant : une session est ouverte, ou des agents d'ailleurs dépendent des siens.
    archiveBlocked: str | None
    # Archivé : les agents à rouvrir avec lui, au choix.
    archivedRoles: list[ArchivedRole]
    can: list[Change]


def shown(conn, name: str) -> Group:
    row = real(conn, name)
    is_active = row["status"] == "active"
    plan = archiving.plan(conn, name) if is_active else None
    blocked = plan and archiving.why_kept(plan)
    written = {kind: Text(name, stored).live(conn) for kind, stored in KINDS.items()}
    return Group(
        name=row["name"], isActive=is_active, version=row["version"], color=row["color"], colors=list(projects.COLORS), folder=row["folder"],
        **{kind: one and Card(**version_of(one), text=one["body"]) for kind, one in written.items()},
        people=[Reading(name=one["name"], place=one["place"]) for one in members.arrivals(conn, name)] if settings.has_humans() else [],
        archive=plan and Leaving(stamp=plan.stamp, roles=[one["name"] for one in plan.roles], tasks=len(plan.demands)), archiveBlocked=blocked,
        archivedRoles=[] if is_active else [ArchivedRole(name=one["name"], isTogether=one["is_together"]) for one in archiving.archived_roles(conn, name)],
        can=["write", "color", "folder", "task", *([] if blocked else ["archive"])] if is_active else ["reopen"])


def real(conn, name: str) -> dict:
    if name == TRANSVERSE:
        raise HTTPException(404, f"« {TRANSVERSE} » range les rôles transverses : ce n'est pas un groupe")
    return projects.project_of(conn, name)


# ---------- Les changements, dans une transaction ouverte ----------

def create(conn, who: Author, name: str, folder: str | None) -> None:
    projects.write(conn, name, "active", folder, who, 0)


def write(conn, who: Author, name: str, kind: Kind, text: str, version: int) -> None:
    """Le brief ou l'en cours, sur la version lue : 0 pour la première."""
    real(conn, name)
    place = Text(name, KINDS[kind])
    texts.check_form(place, text, who)
    texts.write(conn, place, text, who, version)


def move(conn, who: Author, name: str, folder: str | None, version: int) -> None:
    projects.write(conn, name, active(conn, name)["status"], folder, who, version)


def paint(conn, who: Author, name: str, color: str | None) -> None:
    active(conn, name)
    projects.paint(conn, name, color, who)


def archive(conn, who: Author, speaker: Speaker, name: str, stamp: str) -> None:
    real(conn, name)
    archiving.archive(conn, name, stamp, who, speaker)


def reopen(conn, who: Author, name: str, version: int, roles: Iterable[str]) -> None:
    real(conn, name)
    archiving.reopen(conn, name, version, set(roles), who)


def active(conn, name: str) -> dict:
    row = real(conn, name)
    if row["status"] != "active":
        raise HTTPException(409, f"« {name} » est archivé : rouvre-le d'abord.")
    return row
