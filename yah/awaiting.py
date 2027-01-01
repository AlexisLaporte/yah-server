"""Ce qui attend la personne sur « Pour moi », en plus de ce qu'elle a noté (todos.py) : les questions des agents, à leur écran ou dans une demande ; les
tâches qu'ils lui confient ; ceux qui se sont arrêtés sur une tâche ; et ce qui est à lire. Rien n'est calculé ici qui ne le soit déjà par threads.py et team.py."""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel

from . import delivery, gestures, threads
from .moves import Speaker, say, touch
from .rules import PERSON, Refused, key
from .team import activity, count_at_screen, since, team

EXCERPT, EARLIER = 280, 30
DONE, UNDONE = "Fait.", "Rouverte : ce n'était pas fini."
RESUME = ("Reprends cette tâche : avance-la, clos-la, ou écris ce qu'elle attend. Cette relance ne donne aucun accord : s'il t'en faut un, "
          "pose la question.")
# Arrêtée pour de bon : ni tapée à l'invite, ni découpée en étapes que d'autres font.
STOPPED = """SELECT t.id FROM threads t WHERE t.id = ANY(%s) AND t.status = 'ouverte' AND t.channel <> 'invite'
             AND NOT EXISTS (SELECT 1 FROM threads s WHERE s.part_of = t.id AND s.status = 'ouverte' AND s.assignee_key <> t.assignee_key)"""


EARLIER_READ = f"""{threads.FOR_PERSON} IS NOT TRUE AND t.channel <> 'invite'
                   AND EXISTS (SELECT 1 FROM thread_reads r WHERE r.thread_id = t.id AND r.actor_key = '{PERSON}')
                   AND EXISTS (SELECT 1 FROM thread_messages m WHERE m.thread_id = t.id AND m.author_key <> '{PERSON}' AND m.kind <> 'rangee')"""


class Asked(BaseModel):
    """Ce qu'un agent lui demande : une question, avec ses réponses (`options`), ou une tâche à faire. À deux, c'est toujours une tâche, même quand
    l'agent propose des réponses."""
    id: int
    subject: str
    text: str
    options: list[str]
    blocking: bool
    # Sa réponse vaut jusque-là : jamais plus loin que ce que `text` montre, ou que `unseen` annonce.
    upTo: int
    # Les messages d'avant ce tour qu'elle n'a pas lus : ils ne sont pas dans `text`, la page de la tâche les montre.
    unseen: int
    role: str | None
    group: str | None
    # Depuis quand c'est à elle.
    since: int
    due: str | None
    isUrgent: bool
    # À deux : l'agent la porte avec elle, et la reprend quand elle répond. Sinon, sa réponse la clôt.
    isShared: bool
    # Demandé par une personne d'un groupe, pas par un agent.
    isHuman: bool
    # Écrit par yah lui-même (threads.author_of), pas par un agent.
    isOwn: bool
    # Elle peut la rendre à l'agent : « Non, fais-le toi ».
    canHandOver: bool


class AtScreen(BaseModel):
    """Une question ouverte à l'écran d'un agent : elle s'y répond."""
    role: str
    group: str | None
    since: int


class Stopped(BaseModel):
    """La tâche en cours d'un agent qui n'y travaille plus, et que rien ne retient."""
    id: int
    subject: str
    role: str
    group: str | None
    since: int
    due: str | None
    isUrgent: bool


class ToRead(BaseModel):
    """Un message : ce qu'un agent lui dit (`info`), sa réponse ou son résultat sur ce qu'elle a demandé, ou la suite d'un échange où elle est."""
    id: int
    kind: Literal["info", "reply", "result", "other"]
    subject: str
    role: str | None
    text: str | None
    at: int
    # Une tâche qui a son jour, annoncée une fois : rien à faire avant.
    returnsOn: str | None


class PutOff(BaseModel):
    """Ce qu'elle porte et qui a son jour : rangé jusque-là."""
    id: int
    subject: str
    role: str | None
    group: str | None
    returnsOn: str
    due: str | None


class Awaiting(BaseModel):
    # À décider.
    asked: list[Asked]
    # À faire.
    tasks: list[Asked]
    screens: list[AtScreen]
    stopped: list[Stopped]
    toRead: list[ToRead]
    putOff: list[PutOff]
    # Le dernier message que « À lire » montre : « Tout marquer lu » s'arrête là.
    readTo: int
    # Tous ses agents sont en pause : rien ne part.
    isPaused: bool


NOTHING = Awaiting(asked=[], tasks=[], screens=[], stopped=[], toRead=[], putOff=[], readTo=0, isPaused=False)


def everything(conn) -> Awaiting:
    roles = [role for group in team(conn)["groups"] for role in group["roles"]]
    group_of = {key(role["role"]): role["group"] for role in roles}
    waiting = threads.for_person(conn)
    said = threads.messages(conn, [one["id"] for one in waiting])
    asked = [asked_of(conn, one, said[one["id"]], group_of) for one in sorted(filter(threads.is_asked, waiting), key=lambda one: (not one["blocking"], one["priority"] != "P1", one["id"]))]
    news = [one for one in waiting if not threads.is_asked(one)]
    return Awaiting(
        asked=[one for one in asked if is_decision(one)], tasks=[one for one in asked if not is_decision(one)],
        screens=[AtScreen(role=role["role"], group=role["group"], since=max(asking)) for role in roles
                 if (asking := [since(one) for one in role["open"] if activity(one) == "waiting"])],
        stopped=stopped(conn, roles),
        toRead=[message(one, said[one["id"]]) for one in reversed(news)],
        putOff=[PutOff(id=one["id"], subject=one["subject"], role=(who := one["partner"] or one["author"]), group=group_of.get(key(who or "")),
                       returnsOn=one["returnsOn"], due=one["due"]) for one in threads.put_off(conn)],
        readTo=max((said[one["id"]][-1]["id"] for one in news), default=0),
        isPaused=delivery.public(delivery.load(conn))["paused"] is not None)


def is_decision(one: Asked) -> bool:
    return bool(one.options) and not one.isShared


def asked_of(conn, one: dict, said: list[dict], group_of: dict[str, str | None]) -> Asked:
    """À deux, le mot avec lequel l'agent lui a donné le tour dit ce qu'il attend : le texte part de là, avec tout ce qui a suivi."""
    turn = next((each for each in reversed(said) if each["kind"] == "passee"), None)
    who = one["partner"] or one["author"]
    start = turn["id"] if turn and one["partner"] and turn["text"] else 0
    seen = next((reader["upTo"] for reader in one["readers"] if reader["actor"] == PERSON), 0)
    unseen = [each for each in worded(one, said) if seen < each["id"] < start and each["author"] != PERSON]
    return Asked(id=one["id"], subject=one["subject"], role=who, group=group_of.get(key(who or "")), options=one["options"] or [], blocking=one["blocking"],
                 text=body(one, [each for each in said if each["id"] >= start], who), upTo=said[-1]["id"], unseen=len(unseen), since=(turn or one)["at"], due=one["due"],
                 isUrgent=one["priority"] == "P1", isShared=one["partner"] is not None, isHuman=who is not None and gestures.is_human(conn, key(who)),
                 isOwn=who == "yah" and one["channel"] == "page", canHandOver=key(who or "") in group_of and (one["partner"] is not None or not one["options"]))


def message(one: dict, said: list[dict]) -> ToRead:
    is_hers = PERSON in (key(one["author"] or ""), key(one["partner"] or ""))
    kind = "info" if one["kind"] == "info" else "other" if not is_hers else "reply" if one["status"] == "ouverte" else "result"
    # Sur ce qu'elle a demandé ou délégué, celui qui parle est l'agent, pas elle.
    speaker = next((each["author"] for each in reversed(said) if each["author"] and key(each["author"]) != PERSON), one["assignee"]) if is_hers else one["partner"] or one["author"]
    return ToRead(id=one["id"], kind=kind, subject=one["subject"], role=speaker, text=excerpt(one, said), at=one["last"]["at"],
                  returnsOn=one["returnsOn"] if threads.is_hers(one) else None)


def earlier(conn) -> list[ToRead]:
    """Les messages déjà lus, les derniers d'abord ; ce qu'elle a tapé à l'invite d'une session n'en est pas."""
    read = [threads.header(row) for row in threads.select(conn, EARLIER_READ, (), "(SELECT max(id) FROM thread_messages m WHERE m.thread_id = t.id) DESC", EARLIER)]
    said = threads.messages(conn, [one["id"] for one in read])
    return [message(one, said[one["id"]]) for one in read]


def worded(one: dict, said: list[dict]) -> list[dict]:
    """Ceux qui disent quelque chose ; ni son sujet, ni ce que la personne a dit en la closant ou en la rouvrant, n'y est redit."""
    return [each for each in said if each["text"] and each["text"].strip() != one["subject"]
            and not (each["kind"] in ("faite", "rouverte") and each["author"] and key(each["author"]) == PERSON)]


def body(one: dict, said: list[dict], who: str | None) -> str:
    """Ce qui est écrit dans la demande. `who`, qu'on lit déjà au-dessus, n'est pas redit ; un autre, ou un message adressé à quelqu'un, dit de qui il est et à qui."""
    def head(each: dict) -> str:
        to = [name for name in each["to"] if name != PERSON]
        is_own = each["author"] is None and each["channel"] in ("rappel", "etapes", "conversion")
        if each["author"] == who and not is_own and not to:
            return ""
        by = "Toi" if each["author"] == PERSON else "yah" if is_own else f"« {each['author']} »" if each["author"] else "Une session sans rôle"
        return f"{by}{', à ' + ', '.join(f'« {name} »' for name in to) if to else ''} : "
    return "\n\n".join(head(each) + each["text"] for each in worded(one, said))


def excerpt(one: dict, said: list[dict]) -> str | None:
    text = next((each["text"] for each in reversed(said) if each["text"] and each["author"] != PERSON), None)
    if text is None or text.strip() == one["subject"]:
        return None
    return text if len(text) <= EXCERPT else text[:EXCERPT].rsplit(" ", 1)[0] + "…"


def stopped(conn, roles: list[dict]) -> list[Stopped]:
    """Le plus récemment arrêté d'abord : c'est là qu'une relance sert. Un rôle qui attend quelqu'un n'est pas à l'arrêt."""
    held = [role for role in roles if role["stalledSince"] and not role["waitsOn"]]
    real = {row["id"] for row in conn.execute(STOPPED, ([role["now"]["id"] for role in held],)).fetchall()}
    found = [Stopped(**{name: role["now"][name] for name in ("id", "subject", "due")}, role=role["role"], group=role["group"], since=role["stalledSince"],
                     isUrgent=role["now"]["priority"] == "P1") for role in held if role["now"]["id"] in real]
    return sorted(found, key=lambda one: (not one.isUrgent, -one.since))


def count(conn) -> int:
    """La pastille de « Pour moi » : ce que la page met « à décider » et « à faire », ni plus ni moins."""
    noted = conn.execute("SELECT count(*) AS n FROM todos WHERE assignee = %s AND status = 'ouverte' OR status = 'proposee'", (PERSON,)).fetchone()["n"]
    return threads.count_asked(conn) + noted + count_at_screen(conn)


# ---------- Les gestes, dans une transaction ouverte par gestures.begin ----------

def resume(conn, who: Speaker, number: int) -> None:
    """Elle relance un agent sur sa tâche : un message de plus, qui rouvre sa session si elle est fermée. Elle n'entre pas dans
    l'échange : la suite ne vient pas dans « À lire »."""
    row = threads.one(conn, number)
    gestures.check_open(row)
    if row["kind"] != "demande" or row["assignee_key"] == PERSON or gestures.is_human(conn, row["assignee_key"]):
        raise Refused("seule la tâche d'un agent se relance")
    say(conn, row["id"], who, "message", RESUME, joins=False)
    touch(conn, row["id"])


def finish(conn, who: Speaker, number: int, up_to: int) -> None:
    """« C'est fait » : une tâche qu'elle porte, seule ou à deux, est close sans un mot de plus."""
    row = carried(conn, number)
    gestures.close(conn, who, row["id"], "faite", DONE, row["version"], up_to, is_final=True)


def undo(conn, who: Speaker, number: int) -> None:
    """Elle revient sur son « C'est fait » : la tâche est de nouveau à elle."""
    row = carried(conn, number)
    last = threads.messages(conn, [row["id"]])[row["id"]][-1]
    if row["status"] != "faite" or last["kind"] != "faite" or last["author"] is None or key(last["author"]) != PERSON:
        raise HTTPException(409, "elle a changé entre-temps : recharge la page")
    gestures.reopen(conn, who, row["id"], UNDONE)


def carried(conn, number: int) -> dict:
    row = threads.one(conn, number)
    if row["assignee_key"] != PERSON:
        raise HTTPException(409, f"la demande {row['id']} n'est pas à toi")
    return row


def read_all(conn, who: Speaker, up_to: int) -> None:
    """Tout ce qui était à lire jusqu'à ce message ; les demandes restent."""
    news = [one["id"] for one in threads.for_person(conn) if not threads.is_asked(one)]
    for number, said in threads.messages(conn, news).items():
        if shown := [one["id"] for one in said if one["id"] <= up_to]:
            gestures.read(conn, who, number, shown[-1])
