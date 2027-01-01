"""Les tâches telles que l'application les montre (routes/task_api.py) : la liste, une tâche entière, et les gestes de la personne.
`can` dit lesquels sont permis maintenant : l'écran n'en décide pas, et chaque geste se vérifie encore quand il est fait (gestures.py)."""
import datetime
from typing import Literal

from . import actors, agenda, alone, awaiting, gestures, history, members, progress, settings, threads, turns
from .humans import hand
from .moves import Speaker
from .rules import PERSON, TRANSVERSE, Refused, is_line, key
from .site import Shown, Step, Urgency, Whole
from .team import team
from .ui_boite import gesture_of

Column = Literal["now", "dated", "later"]
Priority = Literal["P1", "P2", "P3"]
Status = Literal["ouverte", "faite", "abandonnee"]
Which = Literal["open", "mine", "closed"]
# answer : répondre, ce qui la clôt ou la rend à l'agent ; done : « C'est fait » ; handOver : « Non, fais-le toi » ; putOff : la ranger jusqu'à un jour ; undo : revenir dessus ; close : fermer sans répondre ;
# when : sa file, ses dates, sa priorité ; step : lui ajouter une étape ; assign : la confier à un autre.
Gesture = Literal["answer", "message", "done", "handOver", "putOff", "undo", "close", "reopen", "read", "star", "when", "step", "assign", "delegate", "resume", "openTo"]
SUBJECT = 120
CLOSINGS = ("faite", "abandonnee")


class TaskSummary(Shown):
    """Une tâche dans une liste."""
    id: int
    subject: str
    kind: Literal["demande", "info"]
    status: Status | None
    author: str | None
    assignee: str | None
    # À deux : l'agent qui la porte avec elle.
    partner: str | None
    # Qui en répond, et qui la fait pour lui ; sans délégué, le responsable la fait.
    responsible: str | None
    delegate: str | None
    # Le groupe où le travail se fait ; « _ », les rôles transverses.
    group: str | None
    # None : elle attend quelqu'un d'extérieur, ou elle est close.
    column: Column | None
    urgency: Urgency
    starred: bool
    blocking: bool
    # Combien de tâches l'attendent.
    blocks: int
    priority: Priority | None
    due: str | None
    returnsOn: str | None
    waitingFor: str | None
    owner: str | None
    # Ce qu'elle a tapé à l'invite d'une session, et qui se clôt à la fin du tour.
    isTyped: bool
    whole: Whole | None
    stepsClosed: int
    stepsTotal: int
    result: str | None
    # Cherchée par un mot qui n'est ni dans le sujet, ni dans le résultat : le passage du message où il est.
    excerpt: str | None
    at: int
    changedAt: int
    closedAt: int | None
    can: list[Gesture]


class TaskPage(Shown):
    tasks: list[TaskSummary]
    # Le repère de la suite (`after`) ; None à la fin.
    next: str | None


class TaskMessage(Shown):
    id: int
    author: str | None
    # Ce que fait ce message, en clair (« passée de … à … ») ; vide pour un simple message.
    gesture: str
    # À qui il s'adresse ; vide : à tous ceux qui la suivent.
    to: list[str]
    text: str | None
    at: int


class TaskStep(Step):
    blocking: bool
    result: str | None


class Opened(Shown):
    """Une personne extérieure au groupe, qui lit cette tâche et rien d'autre (alone.py)."""
    account: int
    name: str


class WholeTask(TaskSummary):
    # À rendre avec chaque geste qui la range : refusé si elle a changé depuis.
    version: int
    # Le dernier message montré : un geste ne vaut que jusque-là.
    upTo: int
    ref: str | None
    reminders: list[str]
    options: list[str]
    messages: list[TaskMessage]
    # Quand c'est à elle : le message par lequel on lui a donné le tour, à montrer avant l'échange. Sinon None.
    turnId: int | None
    steps: list[TaskStep]
    # L'humain d'un groupe qui la porte, ou ceux à qui elle est ouverte seule, et qui liront ce qu'elle y écrit.
    guest: str | None
    openedTo: list[Opened]
    # Son agent s'est arrêté dessus.
    stoppedSince: int | None


def humans(conn) -> frozenset[str]:
    return frozenset(row["name_key"] for row in conn.execute("SELECT name_key FROM actors WHERE kind = 'human'").fetchall())


def can(one: dict, guests: frozenset[str]) -> list[Gesture]:
    """`one` : son en-tête (threads.header) et sa colonne."""
    is_hers = one["assignee"] == PERSON
    hers = next((reader for reader in one["readers"] if reader["actor"] == PERSON), None)
    found: list[Gesture] = []
    if one["kind"] == "info":
        found = ["message"] if hers and (one["to"] or {}).get("actor") == PERSON else []
    elif one["status"] != "ouverte":
        is_last = one["last"]["author"] == PERSON and one["last"]["kind"] in CLOSINGS
        if (is_hers and is_last) or (not is_hers and PERSON in (one["author"], one["partner"])):
            found.append("reopen")
        if is_hers and is_last and one["status"] == "faite":
            found.append("undo")
    elif is_hers:
        found = ["answer", "message", "close", "putOff"]
        if one["partner"] or not one["options"]:
            found.append("done")
            if one["partner"] or key(one["author"] or "yah") not in guests | {PERSON, "yah"}:
                found.append("handOver")
        # Ce qu'un humain d'un groupe lui demande pour un agent, c'est elle qui le lui passe (humans.py).
        if one["author"] and key(one["author"]) in guests:
            found.append("assign")
        elif settings.has_delegates():
            if one["partner"] or not one["options"]:
                found.append("delegate")
            if not one["partOf"]:
                found.append("step")
    else:
        found = ["message", "star", "assign"]
        if one["partner"] == PERSON:
            found.append("done")
        if one["column"] is not None:
            found.append("when")
        if not one["partOf"]:
            found.append("step")
        if key(one["assignee"]) not in guests:
            found.append("resume")
    if alone.is_open_to(one):
        found.append("openTo")
    if hers and hers["unread"] and not threads.is_asked(one):
        found.append("read")
    return found


def summary(one: dict, home: str | None, result: str | None, guests: frozenset[str]) -> dict:
    whole = one["partOf"]
    return {**{name: one[name] for name in ("id", "subject", "kind", "status", "author", "assignee", "partner", "responsible", "delegate", "starred", "blocking", "blocks", "priority", "due",
                                             "returnsOn", "waitingFor", "owner", "at", "changedAt", "closedAt")},
            "group": home, "column": one["column"] if one["status"] == "ouverte" else None, "urgency": one["urgency"], "isTyped": one["channel"] == "invite",
            "whole": whole and Whole(id=whole["id"], subject=whole["subject"], role=whole["assignee"]),
            "stepsClosed": progress.closed(one["steps"]), "stepsTotal": len(one["steps"]), "result": result, "excerpt": None, "can": can(one, guests)}


def summaries(conn, rows: list[dict]) -> list[TaskSummary]:
    homes, guests = history.homes(conn, rows), humans(conn)
    said = threads.results(conn, [row["id"] for row in rows if row["status"] in CLOSINGS])
    return [TaskSummary(**summary(one, homes[one["id"]], said.get(one["id"]), guests)) for one in threads.placed(rows)]


def opened(conn, which: Which, group: str | None, role: str | None, q: str) -> TaskPage:
    """Toutes les tâches ouvertes, d'un coup : la plus pressante d'abord, puis dans l'ordre de la file de son porteur."""
    parts, params = ["t.status = 'ouverte'", "t.assignee_key = %s" if which == "mine" else "t.assignee_key <> %s"], [PERSON]
    if group is not None:
        parts.append(f"{history.HOME} = %s")
        params.append(group)
    if role is not None:
        parts.append("t.assignee_key = %s")
        params.append(role)
    if q:
        part, given = history.matching(conn, q)
        parts.append(part)
        params += given
    rows = threads.select(conn, " AND ".join(parts), tuple(params), "(t.queue = 'now') IS TRUE DESC, t.rank, t.id")
    order = {"high": 0, "medium": 1, "low": 2}
    return TaskPage(tasks=summaries(conn, sorted(rows, key=lambda row: (order[agenda.urgency(row)], agenda.weight(row)))), next=None)


def closed(conn, wanted: history.Wanted, after: str | None, limit: int) -> TaskPage:
    """Les tâches finies, la dernière close d'abord ; sans `is_task`, les infos y sont aussi, à l'heure de leur envoi."""
    rows, following = history.page(conn, wanted, limit, after)
    found = summaries(conn, rows)
    passages = history.passages(conn, [one.id for one in found if not history.has_all(history.words_of(wanted.q), one.subject, one.result)], wanted.q)
    return TaskPage(tasks=[one.model_copy(update={"excerpt": passages.get(one.id)}) for one in found], next=following)


def whole(conn, number: int) -> WholeTask:
    row = threads.one(conn, number)
    one = {**threads.whole(conn, [row])[0], "column": agenda.column(row)}
    guests, opened = humans(conn), members.guests_of(conn, number)
    crew = progress.by_name(team(conn))
    carrier = crew.get(one["assignee"])
    is_doing = carrier is not None and carrier["now"] is not None and carrier["now"]["id"] == one["id"] and not carrier["waitsOn"]
    steps = []
    for step in one["steps"]:
        tone, said = progress.of(step, crew)
        steps.append(TaskStep(id=step["id"], subject=step["subject"], role=step["assignee"], tone=tone, said=said, blocking=step["blocking"], result=step["result"]))
    # La même borne que « Pour moi » (awaiting.asked_of) : le dernier tour passé à deux avec un mot, sinon la demande elle-même.
    turn = next((each for each in reversed(one["messages"]) if each["kind"] == "passee"), None)
    asking = None
    if one["status"] == "ouverte" and one["assignee"] == PERSON and one["messages"]:
        asking = turn["id"] if turn and one["partner"] and turn["text"] else one["messages"][0]["id"]
    return WholeTask(
        **summary(one, history.homes(conn, [row])[row["id"]], threads.results(conn, [row["id"]]).get(row["id"]), guests),
        version=one["version"], upTo=one["last"]["id"], ref=one["ref"], reminders=one["reminders"], options=one["options"] or [], turnId=asking,
        messages=[TaskMessage(id=each["id"], author=each["author"], gesture=gesture_of(each), to=each["to"], text=each["text"], at=each["at"]) for each in one["messages"]],
        steps=steps, guest=", ".join(dict.fromkeys([*(name for name in (one["assignee"], one["partner"]) if name and key(name) in guests), *(each.name for each in opened)])) or None,
        openedTo=[Opened(account=each.account, name=each.name) for each in opened],
        stoppedSince=carrier["stalledSince"] if is_doing else None)


# ---------- Les gestes, dans une transaction ouverte par gestures.begin ----------

def answer(conn, who: Speaker, number: int, text: str | None, choice: int | None, up_to: int) -> None:
    """La réponse, une de celles proposées ou un texte libre, clôt la tâche qu'elle porte ; à deux, elle la rend à l'agent."""
    if choice is not None:
        gestures.write(conn, who, number, text, choice, up_to)
    elif text is not None:
        gestures.close(conn, who, number, "faite", text, threads.one(conn, number)["version"], up_to)
    else:
        raise Refused("réponse vide : choisir une option ou écrire un texte")


def finish(conn, who: Speaker, number: int, text: str | None, up_to: int) -> None:
    """À deux, la personne dit que c'est fini, que ce soit son tour ou non."""
    gestures.close(conn, who, number, "faite", text or awaiting.DONE, threads.one(conn, number)["version"], up_to, is_final=True)


def hand_over(conn, who: Speaker, number: int, text: str | None, up_to: int) -> None:
    turns.hand_over(conn, who, number, text, up_to)


def close(conn, who: Speaker, number: int, up_to: int) -> None:
    gestures.close(conn, who, number, "abandonnee", "Fermée sans réponse.", threads.one(conn, number)["version"], up_to)


def reopen(conn, who: Speaker, number: int, text: str, up_to: int) -> None:
    """Une tâche close repart chez son porteur ; si c'est la personne, son texte est sa nouvelle réponse."""
    row = gestures.reopen(conn, who, number, text)
    if row["assignee_key"] == PERSON:
        gestures.close(conn, who, number, "faite", text, row["version"], up_to)


def star(conn, who: Speaker, number: int, on: bool) -> None:
    row = threads.one(conn, number)
    gestures.check_open(row)
    gestures.star(conn, who, row, on)


def create(conn, who: Speaker, subject: str, text: str | None, role: str | None, human: str | None, group: str | None) -> int:
    """Une tâche neuve : à un agent (`role`), à une personne de `group` (`human`), aux deux, ou à elle-même (`human` : « personne »)."""
    subject = " ".join(subject.split())
    if not is_line(subject, SUBJECT):
        raise Refused(f"dire ce qu'il faut faire, en {SUBJECT} caractères au plus")
    if role is not None and key(role) == PERSON:
        role, human = None, role
    is_own = role is None and human is not None and key(human) == PERSON
    if human is not None and not is_own:
        if group is None:
            raise Refused("group : le groupe où cette personne est entrée")
        return hand(conn, who, group, human, subject, text or subject, agent=role)["id"]
    if role is None and not is_own:
        raise Refused("choisir qui s'en charge : un agent, une personne, ou les deux")
    if role is not None:
        carrier = actors.role_of(conn, role)
        if group is not None and (carrier["group_name"] or TRANSVERSE) != group:
            raise Refused(f"« {carrier['name']} » n'est pas dans « {group} »")
    return gestures.open_thread(conn, who, gestures.Opening("demande", subject, text or subject, actor=PERSON if is_own else carrier["name"]))["id"]


def add_step(conn, who: Speaker, number: int, subject: str, role: str, text: str | None) -> None:
    """Une étape qu'ajoute la personne, chez le rôle qu'elle choisit."""
    (one,) = threads.placed([threads.one(conn, number)])
    if one["assignee"] == PERSON and "step" not in can(one, humans(conn)):
        gestures.check_open(threads.one(conn, number))
        raise Refused("cette tâche ne se découpe pas d'ici")
    subject = " ".join(subject.split())
    if not subject or not is_line(subject, SUBJECT):
        raise Refused(f"dire ce qu'il faut faire, en {SUBJECT} caractères au plus")
    if not key(role) or key(role) == PERSON and not settings.has_delegates():
        raise Refused("choisir l'agent qui s'en charge")
    gestures.open_thread(conn, who, gestures.Opening("demande", subject, text or subject, actor=role, part_of=number))


def delegate(conn, who: Speaker, number: int, role: str, text: str | None, up_to: int) -> None:
    if not settings.has_delegates():
        raise Refused("cette tâche ne se confie pas encore d'ici")
    turns.delegate(conn, who, number, role, text, up_to)


def assign(conn, who: Speaker, number: int, role: str, text: str | None, version: int) -> None:
    """La tâche change de porteur, puis le mot s'y écrit : lui seul, et l'auteur, le reçoivent."""
    if key(role) in ("", PERSON):
        raise Refused("choisir l'agent qui la porte désormais")
    one = gestures.change(conn, who, number, gestures.Change(given=frozenset({"assignee"}), assignee=role), version)
    if text:
        gestures.write(conn, who, one["id"], text, None)


def moved(one: dict, when: str, due: datetime.date | None, reminders: list[datetime.date]) -> dict:
    """Ce qui change dans la tâche `one` (en-tête et `column`) pour qu'elle soit là, avec ces dates : les champs d'un Change, sans ceux qui restent pareils."""
    if when == "later":
        due, reminders = None, []
    elif when == "dated" and not reminders and not due:
        raise Refused("choisis un rappel ou une échéance")
    queue = "now" if when == "now" else "later"
    changes: dict[str, object] = {}
    if when != one["column"] and queue != one["queue"]:
        changes["queue"] = queue
    if (due and due.isoformat()) != one["due"]:
        changes["due"] = due
    if sorted(day.isoformat() for day in set(reminders)) != one["reminders"]:
        changes["reminders"] = sorted(set(reminders))
    return changes


def arrange(conn, who: Speaker, number: int, when: Column, due: datetime.date | None, reminders: list[datetime.date], priority: str | None, version: int) -> None:
    (one,) = threads.placed([threads.one(conn, number)])
    if "when" not in can(one, frozenset()):
        gestures.check_open(threads.one(conn, number))
        raise Refused("cette tâche ne se range pas : elle est à toi, ou elle attend quelqu'un d'extérieur")
    changes = moved(one, when, due, reminders)
    if priority != one["priority"]:
        changes["priority"] = priority
    if changes:
        gestures.change(conn, who, number, gestures.Change(given=frozenset(changes), **changes), version)
