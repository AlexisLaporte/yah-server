"""La fiche d'un agent telle que l'application la montre (routes/agent_api.py) : son texte, son nom, sa place, et ce qu'on peut en changer maintenant.
Les règles sont celles des rôles (actors.py), des équipes (teams.py) et des textes (texts.py)."""
from collections.abc import Callable
from typing import Literal

from fastapi import HTTPException

from . import actors, gestures, humans, names, settings, teams, texts
from .auth import Author
from .documents import Text
from .locks import CHART, lock
from .moves import Speaker
from .rules import TRANSVERSE, key, ms
from .site import Shown

# write : sa fiche ; name, longName ; place : son groupe, son équipe, où il intervient aussi ; team : l'équipe qu'il dirige ;
# private : qui, d'un autre compte, le connaît.
Change = Literal["write", "name", "longName", "place", "team", "private", "archive", "reopen"]


class Version(Shown):
    version: int
    by: str
    at: int


class Card(Version):
    text: str


class Citing(Shown):
    """Un texte qui cite encore un ancien nom de cet agent."""
    group: str
    kind: Literal["brief", "chantier", "role"]
    name: str
    cited: list[str]


class NamedTeam(Shown):
    name: str
    lead: str
    group: str


class Agent(Shown):
    name: str
    longName: str | None
    formerNames: list[str]
    isActive: bool
    # Les autres personnes de son groupe ne le voient pas, ni ses tâches.
    isPrivate: bool
    # Sa version à lui, à rendre avec chaque changement de nom, de place ou d'état ; celle de sa fiche est dans `card`.
    version: int
    # « _ » : les rôles transverses.
    group: str
    team: str | None
    leads: str | None
    helps: str | None
    manager: str | None
    # None : il n'a pas encore de fiche ; l'écrire se fait alors sur la version 0.
    card: Card | None
    versions: list[Version]
    citing: list[Citing]
    # Pourquoi il ne s'archive pas maintenant : sa session est ouverte, ou des agents sont sous lui.
    archiveBlocked: str | None
    can: list[Change]


class Choices(Shown):
    """Où ranger un agent."""
    groups: list[str]
    teams: list[NamedTeam]


class Model(Shown):
    name: str
    line: str
    body: str


def version_of(row: dict) -> dict:
    return {"version": row["version"], "by": row["author_role"] or row["author_machine"], "at": ms(row["at"])}


def versions(conn, role_key: str) -> list[dict]:
    """Toutes les versions de sa fiche, la dernière d'abord, dans tous les groupes où il a été."""
    return conn.execute("SELECT * FROM documents WHERE kind = 'role' AND name_key = %s AND NOT deleted ORDER BY version DESC", (role_key,)).fetchall()


def shown(conn, name: str) -> Agent:
    row = actors.role_of(conn, name)
    is_active, card = row["status"] == "active", actors.card_of(conn, row)
    blocked = why_kept(conn, row) if is_active else None
    return Agent(
        name=row["name"], longName=row["long_name"], formerNames=names.former(row), isActive=is_active, isPrivate=row["is_private"], version=row["version"], group=actors.home_of(row),
        team=row["team_name"], leads=row["leads"], helps=row["helps_name"], manager=row["manager_name"],
        card=card and Card(**version_of(card), text=card["body"]), versions=[Version(**version_of(one)) for one in versions(conn, row["name_key"])],
        citing=[Citing(**one) for one in names.citing(conn, row)],
        archiveBlocked=blocked,
        can=["write", "name", "longName", "place", *(["team"] if row["leads"] else []), *(["private"] if settings.has_places() else []), *([] if blocked else ["archive"])] if is_active else ["reopen"])


def why_kept(conn, row: dict) -> str | None:
    try:
        actors.check_archive(conn, actors.chart(conn), row, actors.Wish(row["group_name"], row["manager_name"], "archived"))
    except HTTPException as refused:
        return str(refused.detail)
    return None


def card_at(conn, name: str, version: int) -> Card | None:
    row = actors.role_of(conn, name)
    return next((Card(**version_of(one), text=one["body"]) for one in versions(conn, row["name_key"]) if one["version"] == version), None)


def choices(conn) -> Choices:
    groups = [row["name"] for row in conn.execute("SELECT name FROM projects WHERE status = 'active' ORDER BY name").fetchall()]
    return Choices(groups=[*groups, TRANSVERSE], teams=[NamedTeam(name=one["name"], lead=one["lead"], group=one["group_name"] or TRANSVERSE) for one in teams.every(conn)])


# ---------- Les changements, dans une transaction ouverte ----------

def active(conn, name: str) -> dict:
    row = actors.role_of(conn, name)
    if row["status"] != "active":
        raise HTTPException(409, f"« {row['name']} » est archivé : rouvre-le d'abord.")
    return row


def group_of(group: str) -> str | None:
    return None if group == TRANSVERSE else group


def chief(conn, team: str | None) -> str | None:
    return teams.named(conn, team)["lead"] if team else None


def write(conn, who: Author, name: str, text: str, version: int) -> None:
    """Sa fiche, sur la version lue : 0 pour la première."""
    place_ = Text(actors.home_of(active(conn, name)), "role", name)
    texts.check_form(place_, text, who)
    texts.write(conn, place_, text, who, version)


def create(conn, who: Author, name: str, group: str, team: str | None, under: str | None = None) -> None:
    actors.write(conn, name, actors.Wish(group_of(group), under or chief(conn, team), "active"), who, 0)


def place(conn, who: Author, name: str, group: str, team: str | None, helps: str | None, version: int, under: str | None = None) -> None:
    """Son groupe, son équipe et celle où il intervient ; un rôle archivé est rouvert du même geste."""
    actors.role_of(conn, name)
    actors.write(conn, name, actors.Wish(group_of(group), under or chief(conn, team), "active", helps=helps or None, is_agreed=True), who, version)


def rename(conn, who: Author, name: str, wanted: str, version: int) -> None:
    row = actors.role_of(conn, name)
    actors.write(conn, name, actors.Wish(row["group_name"], row["manager_name"], "active", name=wanted), who, version)


def entitle(conn, name: str, long_name: str) -> None:
    actors.entitle(conn, active(conn, name)["name_key"], long_name)


def hide(conn, name: str, is_private: bool, outside: Callable[[list[str]], list[str]]) -> None:
    """Le cacher aux autres personnes, ou le leur montrer à partir de maintenant : un geste de la personne seule. `outside` : où elles le connaissent hors de son groupe."""
    if not settings.has_places():
        raise HTTPException(404, "les rôles privés ne sont pas ouverts ici")
    # Tenu d'abord : aucune tâche ne lui arrive entre le contrôle et l'écriture.
    lock(conn, CHART)
    gestures.begin(conn)
    row = active(conn, name)
    if is_private:
        humans.check_hidden(conn, row["name_key"])
        if there := outside(sorted({row["name_key"], *(key(one) for one in (row["name"], *names.former(row)))})):
            raise HTTPException(409, f"« {row['name']} » est déjà connu d'une autre personne : {', '.join(there)}. Retire-l'en d'abord.")
    actors.hide(conn, row["name_key"], is_private)


def archive(conn, who: Author, speaker: Speaker, name: str, version: int) -> None:
    """Ce qu'il portait revient à qui le lui a demandé ; rien n'est supprimé."""
    row = actors.role_of(conn, name)
    actors.write(conn, name, actors.Wish(row["group_name"], row["manager_name"], "archived"), who, version)
    gestures.give_back(conn, speaker, [row["name_key"]], "rôle archivé")


def change_team(conn, who: Author, name: str, wanted: str, lead: str) -> None:
    """L'équipe qu'il dirige : son nom, et qui la dirige."""
    row = active(conn, name)
    if not row["leads"]:
        raise HTTPException(409, f"« {row['name']} » ne dirige plus d'équipe : relis la page.")
    if wanted and wanted != row["leads"]:
        teams.rename(conn, row["leads"], wanted)
    if lead and key(lead) != key(row["name"]):
        teams.give_lead(conn, wanted or row["leads"], lead, who)
