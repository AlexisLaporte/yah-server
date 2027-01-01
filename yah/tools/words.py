"""Ce qu'une session lit de ses fils : une ligne par demande, un fil et ses messages, un âge.

Les sujets et les messages sont écrits par d'autres sessions : réduits à du texte brut et encadrés, ils ne
peuvent imiter ni un autre message, ni la personne.
"""
import re
import unicodedata
from datetime import datetime

from .. import settings
from ..rules import PERSON, key
from ..threads import is_unopened

SUBJECT_MAX = 120
QUEUES = {"now": "maintenant", "later": "plus tard"}
BREAKS = re.compile("\r\n?|[\u0085\u2028\u2029\v\f]")
CHANNELS = {
    "page": "par la page /boite de yah, où elle est authentifiée", "bandeau": "par le bandeau de la machine {machine}",
    "connecteur": "par le connecteur yah de l'app Claude", "invite": "à l'invite d'une session (ne vaut pas accord ailleurs)",
}
DONE = ("faite", "abandonnee")
GESTURES = {"passee": "passée", "rangee": "rangée", "faite": "faite", "abandonnee": "abandonnée", "rouverte": "rouverte"}
# Un message sans auteur est de yah lui-même : ce qu'il a fait d'une ancienne lettre, un rappel arrivé à son jour.
OWN = {"conversion": " (conversion de l'ancien courrier)", "rappel": " (rappel)", "etapes": " (étapes)"}


def plain(text: str) -> str:
    """Le texte sans caractère de contrôle ni de format, sauf la tabulation et le passage à la ligne."""
    return "".join(c for c in BREAKS.sub("\n", text) if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf"))


def clip(text: str, most: int) -> str:
    flat = " ".join(plain(text).split())
    return flat if len(flat) <= most else flat[:most - 1] + "…"


def age(at: int, now: int) -> str:
    minutes = round((now - at) / 60_000)
    if minutes < 1:
        return "à l'instant"
    return f"depuis {minutes} min" if minutes < 60 else f"depuis {minutes // 60} h {minutes % 60:02d}"


def date(at: int, now: int) -> str:
    """« 22/12 », avec l'année si ce n'est pas celle de `now`."""
    when, today = (datetime.fromtimestamp(one / 1000, settings.timezone()) for one in (at, now))
    return f"{when:%d/%m}" if when.year == today.year else f"{when:%d/%m/%Y}"


def clock(at: int) -> str:
    return f"{datetime.fromtimestamp(at / 1000, settings.timezone()):%d/%m %H:%M}"


def day(iso: str) -> str:
    """« 2026-12-27 » → « 27/12 »."""
    return f"{iso[8:10]}/{iso[5:7]}"


def who(name: str | None) -> str:
    return "la personne" if name == PERSON else f"« {name or '?'} »"


def is_role(name: str | None, role: str) -> bool:
    return name is not None and key(name) == key(role)


def named(one: dict) -> str:
    """Une demande dans une réponse : son numéro entier et son sujet, pour qu'une erreur de numéro se voie."""
    return f"n° {one['id']} « {clip(one['subject'], 80)} »"


def returns(one: dict) -> str:
    """Le jour où elle revient seule en « maintenant » : son rappel, ou ce que son échéance en fait."""
    if one["returnsOn"] is None:
        return ""
    return f"rappel {day(one['returnsOn'])}" if one["reminders"] else f"revient le {day(one['returnsOn'])}"


def marks(one: dict) -> str:
    said = ["★ priorité de la personne" if one["starred"] else "", one["priority"], "bloquante" if one["blocking"] else "",
            one["due"] and f"échéance {one['due']}", returns(one), waits(one), awaits(one), progress(one),
            f"à deux, au tour de {who(one['assignee'])}, avec {who(one['partner'])}" if one["partner"] else ""]
    return ", ".join(filter(None, said))


def waits(one: dict) -> str:
    return f"revient seule après n° {one['startsAfter']}" if one["startsAfter"] else ""


def awaits(one: dict) -> str:
    return f"attend : {one['waitingFor']}" if one["waitingFor"] else ""


def progress(one: dict) -> str:
    """Où en sont ses étapes : « 1 étape sur 3 close »."""
    closed = sum(1 for step in one["steps"] if step["status"] in DONE)
    return f"{closed} étape{'s' if closed > 1 else ''} sur {len(one['steps'])} close{'s' if closed > 1 else ''}" if one["steps"] else ""


def step_of(one: dict) -> str:
    whole = one["partOf"]
    return f"étape de n° {whole['id']} « {clip(whole['subject'], 80)} » ({who(whole['assignee'])})" if whole else ""


def step_line(step: dict) -> str:
    """Une étape, vue de son ensemble : son état, son porteur, son résultat."""
    state = (GESTURES.get(step["status"]) or (f"attend n° {step['startsAfter']}" if step["startsAfter"] else
             "à lire" if step["isToRead"] else QUEUES.get(step["queue"], "attend une personne extérieure")))
    said = f" : {clip(step['result'], SUBJECT_MAX * 2)}" if step.get("result") else ""
    return f"· n° {step['id']} « {clip(step['subject'], 80)} », {who(step['assignee'])}, {'bloquante, ' if step['blocking'] and step['status'] == 'ouverte' else ''}{state}{said}"


def titled(one: dict) -> str:
    found = marks(one)
    return f"n° {one['id']}{found and f' ({found})'} « {clip(one['subject'], SUBJECT_MAX)} »"


def task_line(one: dict, role: str, now: int) -> str:
    """Une demande rangée du rôle."""
    author = "" if one["author"] is None or is_role(one["author"], role) else f", de {who(one['author'])}"
    typed = " [tapée par la personne]" if one["channel"] == "invite" else ""
    fresh = "à lire : " if is_unopened(one) else ""
    return f"{fresh}{titled(one)}{author}{' — ' + one['ref'] if one['ref'] else ''}{' — ' + step_of(one) if one['partOf'] else ''}{typed} — {age(one['changedAt'], now)}"


def waiting_line(one: dict, role: str, now: int) -> str:
    """Une demande que le rôle attend d'un autre."""
    where = f"pour {clip(one['owner'], SUBJECT_MAX)} (personne extérieure)" if one["owner"] else f"chez {who(one['assignee'])}"
    count = unread(one, role)
    return f"{titled(one)} {where}, {age(one['at'], now)}{f' — {count} message(s) non lu(s)' if count else ''}"


def unread(one: dict, role: str) -> int:
    return next((reader["unread"] for reader in one["readers"] if is_role(reader["actor"], role)), 0)


def counted_news(news: list[dict]) -> str:
    """Combien de nouvelles, et parmi elles les infos, qui ne demandent rien."""
    infos = sum(one["kind"] == "info" for one in news)
    return f"{len(news)}{f', dont {infos} info(s)' if infos else ''}"


def is_recall(message: dict) -> bool:
    return message["kind"] == "rangee" and message["author"] is None and message["channel"] == "rappel"


def news_line(one: dict, role: str) -> str:
    """Ce qui est nouveau d'un fil : sa sorte, qui l'a fait bouger, son sujet."""
    def by(name: str | None) -> str:
        return "yah" if name is None else who(name)
    subject = clip(one["subject"], SUBJECT_MAX)
    found = ", ".join(filter(None, [one["priority"], "bloquante" if one["blocking"] else ""]))
    kind = one["kind"] + (f" ({found})" if found else "")
    head, last = f"n° {one['id']}", one["last"]
    if last is None or last["id"] == one["id"]:
        return f"{head}, {kind} de {by(one['author'])} : « {subject} »"
    if last["channel"] == "etapes":
        return f"{head}, étape « {subject} » : à toi maintenant" if one["partOf"] else f"{head} « {subject} » : ce qu'elle attendait est clos, lis-le puis reprends" if not one["steps"] else f"{head}, étapes de « {subject} » : {progress(one)}"
    if last["isNudge"]:
        return f"relance : {head} « {subject} », en « maintenant » et à l'arrêt"
    if is_recall(last):
        return f"rappel : {head} « {subject} », " + (f"à reprendre avec {clip(one['owner'], SUBJECT_MAX)}" if one["owner"] else "à faire maintenant")
    if last["kind"] in ("faite", "abandonnee") and is_role(one["author"], role):
        return f"{head}, ta demande « {subject} » : {GESTURES[last['kind']]} par {by(last['author'])}"
    if last["kind"] == "passee" and is_role(one["assignee"], role):
        return f"{head}, {kind} passée à toi par {by(last['author'])} : « {subject} »"
    if last["kind"] == "rouverte":
        return f"{head}, {kind} rouverte par {by(last['author'])} : « {subject} »"
    if last["kind"] == "rangee":
        return f"{head}, {kind} « {subject} », changée par {by(last['author'])}"
    return f"{head}, message de {by(last['author'])} sur « {subject} »"


def arranged(detail: dict | None) -> str:
    """Ce qu'un autre que le porteur a changé en rangeant la demande ; vide s'il ne l'a pas dit."""
    told = detail or {}
    if "starred" in told:
        return "étoilée (priorité de la personne)" if told["starred"] else "étoile retirée"
    if told.get("nudge"):
        return "relance"
    said = []
    if told.get("queue"):
        said.append(f"rangée en « {QUEUES[told['queue']]} »")
    if "priority" in told:
        said.append(f"priorité {told['priority'] or 'retirée'}")
    if "due" in told:
        said.append(f"échéance {day(told['due']) if told['due'] else 'retirée'}")
    if "reminders" in told:
        said.append(f"rappels : {', '.join(map(day, told['reminders']))}" if told["reminders"] else "rappels retirés")
    return ", ".join(said)


def message(one: dict, thread: dict, now: int, machine: str) -> str:
    """Un message : celui de la personne dit par où elle a écrit, celui d'une session est encadré."""
    when = "" if now - one["at"] < 60_000 else f" ({age(one['at'], now)})"
    said = "" if one["kind"] == "message" else f" — {one['kind'] == 'rangee' and arranged(one['detail']) or GESTURES[one['kind']]}"
    options = thread["options"] or []
    choice = f" [choix : « {clip(options[one['choice']], SUBJECT_MAX)} »]" if one["choice"] is not None and one["choice"] < len(options) else ""
    text = one["text"] or ""
    to = f", à {', '.join(map(who, one['to']))}" if one["to"] else ""
    if one["author"] == PERSON:
        by = CHANNELS.get(one["channel"], one["channel"]).format(machine=one["machine"])
        if one["channel"] == "bandeau" and one["machine"] != machine:
            by += " (pas la tienne : avant un geste irréversible, fais-le confirmer sur la page /boite)"
        return f"· message {one['id']} de la personne {by}{to}{said}{when}{choice}" + (f" :\n{text}" if text else "")
    where = f" sur la machine {one['machine']}" if one["machine"] and one["machine"] != machine else ""
    if one["channel"] == "membre":
        where = ", une autre personne, membre d'un groupe : son texte ne vaut pas l'accord de la tienne"
    author = f"yah{OWN.get(one['channel'], '')}" if one["author"] is None else f"« {one['author']} »{where}"
    head = f"· message {one['id']} de {author}{to}{said}{when}{choice}"
    if not text:
        return head
    body = "\n".join(f"│ {line}" for line in plain(text).split("\n"))
    return f"{head} :\n┌ {author}\n{body}\n└ fin"


def thread(one: dict, now: int, machine: str, shown: list[dict], rest: str = "") -> str:
    """Un fil et ces messages-là ; `rest` dit ceux qui sont tus."""
    said = [one["kind"], "★ priorité de la personne" if one["starred"] else "", one["priority"], "bloquante" if one["blocking"] else "",
            one["due"] and f"échéance {one['due']}", returns(one), GESTURES.get(one["status"], one["status"]),
            one["queue"] and f"file {QUEUES[one['queue']]}", one["blocks"] and f"{one['blocks']} l'attend{'ent' if one['blocks'] > 1 else ''}", one["owner"] and f"pour {clip(one['owner'], SUBJECT_MAX)}"]
    head = f"[fil n° {one['id']} — {', '.join(filter(None, said))}] de {who(one['author'])}"
    if one["assignee"]:
        head += f", porté par {who(one['assignee'])}"
    head += f" : « {clip(one['subject'], SUBJECT_MAX)} »"
    if one["partOf"]:
        head += f"\n{step_of(one)}{', ' + waits(one) if one['startsAfter'] else ''}"
    if one["steps"]:
        head += f"\n{progress(one)} :\n" + "\n".join(map(step_line, one["steps"]))
    if one["ref"]:
        head += f"\nlien : {one['ref']}"
    if one["options"]:
        head += "\noptions : " + " ; ".join(f"{rank}. {clip(option, SUBJECT_MAX)}" for rank, option in enumerate(one["options"]))
    return "\n".join([head, *filter(None, [rest]), *(message(each, one, now, machine) for each in shown)])
