"""Ce que le site montre à la personne (site/, routes/site.py) : l'équipe, un rôle et ce qui l'attend, tirés de team.py et
de threads.py. Ces modèles sont aussi les types du site : scripts/site-schema.py en rend le schéma, dont site/src/api/schema.ts est tiré."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from . import openings, progress, threads
from .awaiting import Stopped
from .awaiting import stopped as stopped_of
from .documents import LIVE
from .names import Names
from .rules import PERSON, TRANSVERSE, key, ms
from .team import activity, since, team

State = Literal["waiting", "working", "idle", "closed"]
Urgency = Literal["high", "medium", "low"]
ABOUT = 160
CLOSED = 10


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


class Startup(Shown):
    """Sa session est arrêtée au démarrage par une question de Claude Code : approuver ce dossier, ou une autre à son écran. Il y répond sur cette machine."""
    machine: str
    reason: Literal["trust", "screen"]
    folder: str | None


class Opening(Shown):
    """La dernière ouverture demandée d'ici : demandée, prise par la machine, restée sans suite, trop tard, ou refusée (`why`)."""
    state: openings.State
    at: int
    why: openings.Refusal | None


class Counts(Shown):
    news: int
    # Parmi les nouvelles, celles qui ne demandent rien.
    infos: int
    now: int
    later: int
    waiting: int


class Role(Shown):
    name: str
    # Pour l'affichage seulement : « Chief Technical Officer » pour « atelier cto ».
    longName: str | None
    # Un rôle que yah ne tient pas : une session ouverte l'a nommé.
    isKnown: bool
    manager: str | None
    # L'équipe qu'il dirige, et celle où il intervient en plus de la sienne.
    leads: str | None
    helps: str | None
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
    # Fermé : un clic peut demander son ouverture à sa machine ; sinon, `cannotOpen` dit pourquoi.
    canOpen: bool
    cannotOpen: str | None
    opening: Opening | None
    startup: Startup | None


class Project(Shown):
    name: str
    title: str
    # La couleur de son nom (projects.COLORS), ou rien.
    color: str | None = None
    # Ce que son brief en dit d'abord.
    about: str
    # Les tâches ouvertes de ses agents, et combien sont à l'arrêt.
    tasks: int
    stopped: int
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
    # La pastille du menu : ce qui attend un geste d'elle.
    waiting: int = 0
    priorities: list[Priority]
    projects: list[Project]
    # Des rôles ouverts dans un projet que yah ne tient pas.
    strays: list[Role]
    alone: list[Session]
    machines: list[Machine]
    archivedProjects: int
    # Le service en ligne a une page de compte et des groupes partagés.
    hasAccount: bool = False


class Question(Shown):
    """Une demande du rôle à la personne, à laquelle elle répond sans quitter la conversation."""
    id: int
    subject: str
    text: str
    options: list[str]
    blocking: bool
    upTo: int


class Passed(Shown):
    """Un fil où il n'a rien à faire maintenant : une nouvelle, ce qu'il attend, ou ce qui est fini. `who` : l'autre."""
    id: int
    subject: str
    who: str | None
    said: str | None
    at: int


class RolePage(Shown):
    role: Role
    project: str | None
    # Sa tâche en cours, s'il s'est arrêté dessus.
    stopped: list[Stopped]
    news: list[Passed]
    waiting: list[Passed]
    closed: list[Passed]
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


class Doors:
    """Ce qu'il faut savoir pour ouvrir un rôle fermé, lu une fois pour toute la page."""

    def __init__(self, conn):
        self.lasts, self.asked, self.left = openings.last_of(conn), openings.latest(conn), openings.departures_of(conn)
        self.rows = {row["name_key"]: row for row in conn.execute("SELECT name_key, name, status FROM actors WHERE kind = 'role'").fetchall()}

    def of(self, one: dict) -> dict:
        row = self.rows.get(key(one["role"]))
        if row is None or one["open"]:
            return {"canOpen": False, "cannotOpen": None, "opening": None, "startup": None}
        last, asked = self.lasts.get(row["name_key"]), self.asked.get(row["name_key"])
        reason = openings.why_not(row, last, self.left.get(row["name_key"]))
        # Ouverte puis refermée depuis : cette demande-là a eu sa suite.
        is_past = asked and last and asked["state"] != "asked" and (last.get("closedAt") or 0) > ms(asked["taken_at"] or asked["asked_at"])
        is_stopped = last and last.get("startup") and not last["stale"]
        return {"canOpen": reason is None and not (asked and asked["state"] in ("asked", "starting")), "cannotOpen": reason,
                "opening": Opening(state=asked["state"], at=ms(asked["asked_at"]), why=asked["refusal"]) if asked and not is_past and not is_stopped else None,
                "startup": Startup(machine=last["machine"], reason=last["startup"], folder=last.get("cwd") if last["startup"] == "trust" else None) if is_stopped else None}


def with_doors(conn, roles: list[dict]) -> list[dict]:
    """Les mêmes rôles, chacun avec de quoi l'ouvrir ou ce qui l'arrête (`door`), pour les pages sans application."""
    doors = Doors(conn)
    return [{**one, "door": doors.of(one)} for one in roles]


def role_of(one: dict, doors: Doors) -> Role:
    last, resume = max(one["open"], key=since, default=None), one["resume"]
    return Role(
        name=one["role"], longName=one["longName"], isKnown=one["rank"] is not None, manager=one["manager"], leads=one["leads"], helps=one["helps"], state=one["state"], since=one["since"], machine=(last or resume or {}).get("machine"),
        sessions=[session_of(each) for each in one["open"]], current=one["now"] and task_of(one["now"]),
        restingSince=one["stalledSince"], waitsOn=one["waitsOn"], asks=one["waitsPerson"]["open"],
        blocking=one["waitsPerson"]["blocking"], counts=Counts(**one["counts"]), **doors.of(one))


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


def briefs_of(conn) -> dict[str, str]:
    return {row["group_name"]: row["body"] or "" for row in conn.execute(f"{LIVE} WHERE NOT deleted AND kind = 'brief'").fetchall()}


def first_words(brief: str) -> str:
    """Le premier paragraphe d'un texte, sans ses titres."""
    for block in brief.split("\n\n"):
        if said := " ".join(line.strip() for line in block.splitlines() if not line.startswith("#")).strip():
            return said if len(said) <= ABOUT else said[:ABOUT].rsplit(" ", 1)[0] + "…"
    return ""


def carried_by(conn) -> dict[str, int]:
    """Par rôle, sous son nom d'aujourd'hui, les tâches ouvertes qu'il porte ; ce que la personne a tapé à l'invite n'en est pas une."""
    return {row["name"]: row["n"] for row in conn.execute(
        """SELECT a.name, count(*) AS n FROM threads t JOIN actors a ON a.name_key = t.assignee_key
           WHERE t.status = 'ouverte' AND t.kind = 'demande' AND t.channel <> 'invite' GROUP BY a.name""").fetchall()}


def whole_team(conn, person: str) -> Team:
    found = team(conn)
    known = conn.execute("SELECT name, status, color FROM projects ORDER BY name").fetchall()
    status, colors = {row["name"]: row["status"] for row in known}, {row["name"]: row["color"] for row in known}
    active = {TRANSVERSE, *(name for name, said in status.items() if said == "active")}
    listed = [group for group in found["groups"] if group["group"] in active]
    named = {group["group"] for group in listed}
    halted = [one.group for one in stopped_of(conn, [role for group in listed for role in group["roles"]])]
    briefs, carried, doors = briefs_of(conn), carried_by(conn), Doors(conn)

    def shown(name: str, roles: list[dict]) -> Project:
        return Project(name=name, title=title_of(name), color=colors.get(name), about=first_words(briefs.get(name, "")), tasks=sum(carried.get(one["role"], 0) for one in roles),
                       stopped=halted.count(name), roles=[role_of(one, doors) for one in roles])
    projects = [shown(group["group"], group["roles"]) for group in listed] + [shown(name, []) for name in sorted(active - named - {TRANSVERSE})]
    opened = [one["machine"] for group in found["groups"] for role in group["roles"] for one in role["open"]] + [
        one["machine"] for one in found["alone"]["open"]]
    return Team(
        person=person, awaiting=awaiting(conn), priorities=priorities(conn), projects=projects,
        strays=[role_of(one, doors) for group in found["groups"] if group["group"] not in active for one in group["roles"]],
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


def passed(one: dict, who: str | None, at: int, said: str | None = None) -> Passed:
    return Passed(id=one["id"], subject=one["subject"], who=who, said=said and first_words(said), at=at)


def role_page(conn, name: str) -> RolePage | None:
    """None : aucun rôle actif ni aucune session ouverte de ce nom, ou de cet ancien nom."""
    known = Names(conn)
    role_key = known.key(name)
    found = team(conn)
    for group in found["groups"]:
        for one in group["roles"]:
            if known.key(one["role"]) == role_key:
                views, crew = threads.views(conn, role_key), progress.by_name(found)
                return RolePage(role=role_of(one, Doors(conn)), project=group["group"], questions=questions(conn, role_key), stopped=stopped_of(conn, [one]),
                                news=[passed(each, each["author"], each["last"]["at"]) for each in views["news"]],
                                waiting=[passed(each, each["owner"] or each["assignee"], each["at"]) for each in views["waiting"]],
                                closed=[passed(each, each["author"], each["closedAt"], each["result"]) for each in threads.closures(conn, [role_key], CLOSED)],
                                now=[listed(each, crew) for each in views["now"]], later=[listed(each, crew) for each in views["later"]])
    return None
