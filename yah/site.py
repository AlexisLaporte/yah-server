"""Ce que le site montre à la personne (site/, routes/site.py) : l'équipe, un rôle et ce qui l'attend, tirés de team.py et
de threads.py. Ces modèles sont aussi les types du site : scripts/site-schema.py en rend le schéma, dont site/src/api/schema.ts est tiré."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from . import progress, threads
from .names import Names
from .rules import PERSON, TRANSVERSE
from .team import activity, since, team

State = Literal["waiting", "working", "idle", "closed"]
Urgency = Literal["high", "medium", "low"]


class Shown(BaseModel):
    """Un modèle rendu au site : tous ses champs sont toujours là."""
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class Session(Shown):
    sid: str
    name: str | None
    machine: str
    state: State
    since: int
    link: str | None
    hasScreen: bool


class Step(Shown):
    id: int
    subject: str
    role: str
    tone: progress.Tone
    # Son état, dans les mots du lexique.
    said: str


class Whole(Shown):
    id: int
    subject: str
    role: str


class Task(Shown):
    id: int
    subject: str
    urgency: Urgency
    starred: bool
    priority: str | None
    due: str | None


class Listed(Task):
    """Une demande dans la liste d'un rôle, avec ses étapes, ou l'ensemble dont elle est une étape."""
    steps: list[Step]
    whole: Whole | None


class Counts(Shown):
    news: int
    now: int
    later: int
    waiting: int


class Role(Shown):
    name: str
    # Un rôle que yah ne tient pas : une session ouverte l'a nommé.
    isKnown: bool
    manager: str | None
    state: State
    # Depuis quand il est dans cet état ; fermé, depuis quand il l'est, s'il a tourné ces deux derniers jours.
    since: int | None
    machine: str | None
    sessions: list[Session]
    current: Task | None
    restingSince: int | None
    waitsOn: list[str]
    asks: int
    blocking: int
    counts: Counts


class Project(Shown):
    name: str
    title: str
    roles: list[Role]


class Awaiting(Shown):
    """Ce qui attend la personne : une demande à laquelle répondre, ou un fil qu'elle n'a pas lu."""
    id: int
    subject: str
    author: str | None
    isAsked: bool
    blocking: bool
    at: int


class Priority(Shown):
    id: int
    subject: str
    role: str
    starredBy: str | None


class Machine(Shown):
    name: str
    isMute: bool
    publishedAt: int
    mod: str | None
    open: int


class Team(Shown):
    person: str
    awaiting: list[Awaiting]
    priorities: list[Priority]
    projects: list[Project]
    # Des rôles ouverts dans un projet que yah ne tient pas.
    strays: list[Role]
    alone: list[Session]
    machines: list[Machine]
    archivedProjects: int


class Question(Shown):
    """Une demande du rôle à la personne, à laquelle elle répond sans quitter la conversation."""
    id: int
    subject: str
    text: str
    options: list[str]
    blocking: bool
    upTo: int


class RolePage(Shown):
    role: Role
    project: str | None
    questions: list[Question]
    now: list[Listed]
    later: list[Listed]


def session_of(one: dict) -> Session:
    return Session(sid=one["sid"], name=one.get("name"), machine=one["machine"], state=activity(one), since=since(one),
                   link=one.get("link"), hasScreen=bool(one.get("terminal")))


def task_of(one: dict) -> Task:
    return Task(**{name: one[name] for name in ("id", "subject", "starred", "priority", "due")}, urgency=one["urgency"] or "low")


def listed(one: dict, crew: dict[str, dict]) -> Listed:
    steps = []
    for step in one["steps"]:
        tone, said = progress.of(step, crew)
        steps.append(Step(id=step["id"], subject=step["subject"], role=step["assignee"], tone=tone, said=said))
    whole = one["partOf"]
    return Listed(**task_of(one).model_dump(), steps=steps, whole=whole and Whole(id=whole["id"], subject=whole["subject"], role=whole["assignee"]))


def role_of(one: dict) -> Role:
    last, resume = max(one["open"], key=since, default=None), one["resume"]
    return Role(
        name=one["role"], isKnown=one["rank"] is not None, manager=one["manager"], state=one["state"], since=one["since"], machine=(last or resume or {}).get("machine"),
        sessions=[session_of(each) for each in one["open"]], current=one["now"] and task_of(one["now"]),
        restingSince=one["stalledSince"], waitsOn=one["waitsOn"], asks=one["waitsPerson"]["open"],
        blocking=one["waitsPerson"]["blocking"], counts=Counts(**one["counts"]))


def title_of(group: str) -> str:
    return "Rôles transverses" if group == TRANSVERSE else group


def awaiting(conn) -> list[Awaiting]:
    """Les demandes d'abord, les bloquantes en tête, puis les fils non lus."""
    found = [Awaiting(id=one["id"], subject=one["subject"], author=one["author"], isAsked=threads.is_asked(one),
                      blocking=one["blocking"], at=one["last"]["at"]) for one in threads.for_person(conn)]
    return sorted(found, key=lambda one: (not one.isAsked, not one.blocking, one.id))


def priorities(conn) -> list[Priority]:
    rows = threads.select(conn, "t.starred AND t.status = 'ouverte'", (), "t.assignee_key, t.queue, t.rank, t.id")
    by = threads.starred_by(conn, [row["id"] for row in rows])
    return [Priority(id=row["id"], subject=row["subject"], role=row["assignee_name"], starredBy=by.get(row["id"])) for row in rows]


def whole_team(conn, person: str) -> Team:
    found = team(conn)
    status = {row["name"]: row["status"] for row in conn.execute("SELECT name, status FROM projects ORDER BY name").fetchall()}
    active = {TRANSVERSE, *(name for name, said in status.items() if said == "active")}
    listed = [group for group in found["groups"] if group["group"] in active]
    named = {group["group"] for group in listed}
    projects = [Project(name=group["group"], title=title_of(group["group"]), roles=[role_of(one) for one in group["roles"]]) for group in listed]
    projects += [Project(name=name, title=title_of(name), roles=[]) for name in sorted(active - named - {TRANSVERSE})]
    opened = [one["machine"] for group in found["groups"] for role in group["roles"] for one in role["open"]] + [
        one["machine"] for one in found["alone"]["open"]]
    return Team(
        person=person, awaiting=awaiting(conn), priorities=priorities(conn), projects=projects,
        strays=[role_of(one) for group in found["groups"] if group["group"] not in active for one in group["roles"]],
        alone=[session_of(one) for one in found["alone"]["open"]],
        machines=[Machine(name=one["machine"], isMute=one["stale"], publishedAt=one["published_at"], mod=one["mod"],
                          open=opened.count(one["machine"])) for one in found["machines"]],
        archivedProjects=sum(1 for said in status.values() if said != "active"))


def questions(conn, role_key: str) -> list[Question]:
    rows = threads.select(conn, "t.status = 'ouverte' AND t.assignee_key = %s AND t.author_key = %s", (PERSON, role_key),
                          "t.blocking DESC, t.id")
    said = threads.messages(conn, [row["id"] for row in rows])
    return [Question(id=row["id"], subject=row["subject"], options=row["options"] or [], blocking=row["blocking"],
                     text="\n\n".join(one["text"] for one in said[row["id"]] if one["text"]), upTo=said[row["id"]][-1]["id"]) for row in rows]


def role_page(conn, name: str) -> RolePage | None:
    """None : aucun rôle actif ni aucune session ouverte de ce nom, ou de cet ancien nom."""
    known = Names(conn)
    role_key = known.key(name)
    found = team(conn)
    for group in found["groups"]:
        for one in group["roles"]:
            if known.key(one["role"]) == role_key:
                views, crew = threads.views(conn, role_key), progress.by_name(found)
                return RolePage(role=role_of(one), project=group["group"], questions=questions(conn, role_key),
                                now=[listed(each, crew) for each in views["now"]], later=[listed(each, crew) for each in views["later"]])
    return None
