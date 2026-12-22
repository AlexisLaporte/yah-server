"""L'outil task : les demandes que le rôle porte et celles qu'il attend, en quatre vues ; les ranger, les passer, les clore."""
import re
from datetime import datetime, time, timedelta

from .. import gestures, history, settings, threads
from ..rules import PERSON, key, ms
from . import words
from .call import Call, Refusal, action_of, choice, day, fields, flag, need, only, subject, whole
from .send import read

NAME = "task"
DESCRIPTION = (
    "Les demandes que ton rôle porte, et celles qu'il attend, en quatre vues (list) : Nouvelles (arrivées et pas encore "
    "rangées, ou un message non lu), Maintenant (dans l'ordre, la première en cours ; les priorités de la personne, ★, en "
    "tête : elles te sont rappelées jusqu'à ce qu'elles soient finies), Plus tard (datée, elle revient seule en maintenant "
    "le jour dit ; sinon, quand on l'y passe), J'attends (tes demandes chez un autre). Ranger une Nouvelle, ou changer une "
    "place : move (queue, at). Un travail qui dure : découpe-le en tâches à toi (create), à l'impératif et dans tes mots. "
    "Clore : update, status completed avec result (ce qui est fait, avec le commit ou le lien), ou dropped avec la raison ; "
    "une demande reçue, sa clôture arrive à son auteur ; la tienne chez un autre, dropped la retire. Passer à un autre rôle "
    ": update, assignee. Chaque message que la personne tape devient une demande en maintenant, close seule à la fin du tour "
    "qui y répond. Un engagement suivi ailleurs (une issue) : ref. Une demande que tu suis pour une personne extérieure : "
    "owner (dans J'attends). get lit un fil. archive cherche dans ce qui est fini, demandes closes et infos, où ton rôle a "
    "pris part (q, since, until) ; sa réponse dit comment lire un échange entier et avoir la suite. Manager : role, pour un "
    "rôle sous toi. Ce que tu attends de la personne : l'outil ask. Une session sans rôle garde une liste sur son poste.")
PARAMETERS = {
    "action": {"type": "string", "enum": ["list", "get", "create", "update", "move", "archive"], "description": (
        "Défaut : list")},
    "id": {"type": "number", "description": "get, update, move : le numéro"},
    "subject": {"type": "string", "description": (
        "create : la tâche en une ligne, à l'impératif, lisible par la personne sans le fil")},
    "description": {"type": "string", "description": "create : le détail, si besoin"},
    "status": {"type": "string", "enum": ["completed", "dropped", "pending"], "description": (
        "update : completed (faite), dropped (abandonnée, ou ta demande retirée), pending (rouverte)")},
    "result": {"type": "string", "description": (
        "update, avec status : ce qui est fait (avec le commit ou le lien), ou pourquoi tu y renonces")},
    "queue": {"type": "string", "enum": ["now", "later"], "description": "create (défaut now), move : la file"},
    "at": {"type": "number", "description": (
        "create, move : la place dans la file, 1 pour la tête (now : la demande en cours) ; absente, au bout")},
    "priority": {"type": "string", "enum": ["P1", "P2", "P3", ""], "description": (
        "create, update : la priorité (vide la retire)")},
    "due": {"type": "string", "description": "create, update : l'échéance, AAAA-MM-JJ (vide la retire)"},
    "reminders": {"type": "array", "items": {"type": "string"}, "description": (
        "create, update : les jours où elle revient en maintenant, AAAA-MM-JJ ([] les retire)")},
    "ref": {"type": "string", "description": (
        "create, update : le renvoi vers la source (URL https d'une issue GitHub, d'une page de documentation), au lieu d'en "
        "recopier le contenu (vide le retire)")},
    "owner": {"type": "string", "description": "create, update : la personne extérieure pour qui tu la suis (vide le retire)"},
    "assignee": {"type": "string", "description": "update : passe la demande à ce rôle (elle y arrive en Nouvelles)"},
    "blocking": {"type": "boolean", "description": "update, ta demande chez un autre : tu ne peux plus avancer sans elle"},
    "starred": {"type": "boolean", "description": (
        "update : true en fait une priorité de la personne (★), seulement si elle vient de te le demander ; elle seule "
        "retire l'étoile, sur le site")},
    "role": {"type": "string", "description": (
        "Manager : le rôle sous toi dont tu lis ou ranges les demandes ; absent, le tien")},
    "q": {"type": "string", "description": (
        "archive : des mots, cherchés dans le sujet, les messages et les noms des rôles ; un nombre : la fin d'un numéro")},
    "since": {"type": "string", "description": "archive : depuis ce jour, AAAA-MM-JJ"},
    "until": {"type": "string", "description": "archive : jusqu'à ce jour compris, AAAA-MM-JJ"},
    "before": {"type": "string", "description": "archive : la suite, le repère que donne la page d'avant"},
}
ACTIONS = ("list", "get", "create", "update", "move", "archive")
# Ce qu'un update change d'une demande sans la clore ni la passer.
CHANGES = ("priority", "due", "reminders", "ref", "owner", "blocking")
STATUSES = {"completed": "faite", "dropped": "abandonnee"}
FOUND, RESULT_MAX = 20, 200


def run(call: Call, given: dict) -> str:
    action = action_of(given, ACTIONS, "list")
    if action == "get":
        only(given, action, "id")
        return read(call, [call.number(given.get("id"))], True)
    if action == "create":
        return create(call, given)
    asked = str(given.get("role") or "").strip()
    role = call.me if not asked or words.is_role(call.role, asked) else call.report(asked, "Lecture refusée")
    if action == "list":
        only(given, action, "role")
        return listed(call, role)
    if action == "archive":
        return archive(call, given, role)
    call.hold()
    row = call.thread(call.number(given.get("id"), role_key=role["name_key"]))
    if row["kind"] == "info":
        raise Refusal(f"n° {row['id']} est une info : elle se lit, elle ne se range ni ne se clôt.")
    if row["status"] != "ouverte" and given.get("status") != "pending":
        raise Refusal(f"n° {row['id']} est déjà {words.GESTURES[row['status']]} : rien à y changer (pour la rouvrir : status pending).")
    return move(call, given, row, role) if action == "move" else update(call, given, row)


# ---------- Lire ----------

def queues(call: Call, role_key: str) -> dict[str, list[dict]]:
    """Les quatre vues ; dans « plus tard », celles qui reviennent seules d'abord, de la plus proche à la plus lointaine."""
    found = threads.views(call.conn, role_key)
    found["later"].sort(key=lambda one: (one["returnsOn"] is None, one["returnsOn"] or ""))
    return found


def listed(call: Call, role: dict) -> str:
    views, name = queues(call, role["name_key"]), role["name"]
    parts = []
    if views["news"]:
        parts.append(f"Nouvelles ({len(views['news'])}) — les lire : outil send, action read ; les ranger : action move :\n"
                     + "\n".join(f"— {words.news_line(one, name)}" for one in views["news"]))

    def ranked(rows: list[dict]) -> str:
        return "\n".join(f"{rank}. {words.task_line(one, name, call.now)}" for rank, one in enumerate(rows, 1))
    parts.append(f"Maintenant (dans l'ordre, la première en cours) :\n{ranked(views['now'])}" if views["now"] else "Maintenant : rien.")
    if views["later"]:
        parts.append(f"Plus tard :\n{ranked(views['later'])}")
    if views["waiting"]:
        parts.append("J'attends :\n" + "\n".join(words.waiting_line(one, name, call.now) for one in views["waiting"]))
    return "\n\n".join(parts)


def archive(call: Call, given: dict, role: dict) -> str:
    """L'historique où ce rôle a pris part, par pages."""
    only(given, "archive", "role", "since", "until", "q", "before")
    q, before = str(given.get("q") or "").strip()[:200], given.get("before")
    need(before is None or isinstance(before, str) and re.fullmatch(history.CURSOR, before), "before : le repère que donne la page d'avant.")
    wanted = history.Wanted(call.chart.with_those_under(call.me_key), q, actor=role["name_key"],
                            since=start(given["since"], "since") if given.get("since") else None,
                            until=start(given["until"], "until", 1) if given.get("until") else None)
    rows, following = history.page(call.conn, wanted, FOUND, before)
    where = f"{f' pour « {q} »' if q else ''}, parmi ce que « {call.role} » peut lire"
    if role["name_key"] != call.me_key:
        where += f", où « {role['name']} » a pris part"
    if not rows:
        return f"Rien trouvé{where}."
    said = history.said(call.conn, rows)
    count = f"Les {len(rows)} plus récentes" if following else f"{len(rows)} trouvée{'s' if len(rows) > 1 else ''}"
    more = f"\nLa suite : la même action archive, avec before « {following} »." if following else ""
    return (f"{count}{where} :\n" + "\n".join(past(threads.header(row), said.get(row["id"]), call.now) for row in rows)
            + f"\nLire l'échange entier : action get, id {rows[0]['id']}.{more}")


def start(raw: object, name: str, days: int = 0) -> int:
    """Le début de ce jour (ou `days` jours après), en millisecondes."""
    return ms(datetime.combine(day(raw, name) + timedelta(days=days), time(), settings.timezone()))


def past(one: dict, said: str | None, now: int) -> str:
    """Un fil fini : son état et son jour, de qui à qui, puis ce qui s'en retient (son sujet, s'il n'a rien dit)."""
    to = one["to"] or {}
    target = one["assignee"] or to.get("actor")
    receiver = words.who(target) if target else f"le groupe « {to['group']} »" if "group" in to else "tous"
    at = words.date(one["closedAt"] or one["at"], now)
    state = f"info du {at}" if one["kind"] == "info" else \
        f"{'répondue' if one['status'] == 'faite' and target == PERSON else words.GESTURES[one['status']]} le {at}"
    return (f"n° {one['id']} · {state} · {words.who(one['author'])} → {receiver}\n"
            f"  {words.clip(said, RESULT_MAX) if said else '« ' + words.clip(one['subject'], words.SUBJECT_MAX) + ' »'}")


# ---------- Changer ----------

def create(call: Call, given: dict) -> str:
    only(given, "create", "role", "subject", "description", "queue", "at", "priority", "due", "reminders", "ref", "owner")
    need(not given.get("role") or words.is_role(call.role, str(given["role"])),
         "create : une demande à un autre rôle part par l'outil send, kind « demande ».")
    title, found = subject(given), fields(given, "priority", "due", "reminders", "ref", "owner")
    owner = found.get("owner")
    need(not owner or not {"queue", "at"} & given.keys(), "owner : la demande attend une personne extérieure, elle n'est dans aucune file (ni queue, ni at).")
    queue = None if owner else choice(given, "queue", ("now", "later"), "now")
    call.hold()
    place = {} if owner else after(queues(call, call.me_key)[queue], given.get("at"))
    wish = gestures.Opening(kind="demande", subject=title, text=str(given.get("description") or "").strip() or None, actor=call.role,
                            queue=queue, is_placed=bool(place), **place, **found)
    one = call.gesture("création", lambda who: gestures.open_thread(call.conn, who, wish))
    where = f", portée pour {owner} (dans J'attends)" if owner else f" en {words.QUEUES[queue]}"
    return f"Tâche n° {one['id']} créée{where}{returning(one)}."


def after(queue: list[dict], at: object, moved: int | None = None) -> dict:
    """La demande qui précède la place voulue dans cette file, telle qu'elle se lit ; rien, au bout."""
    if at is None:
        return {}
    place = whole(at)
    need(place, "at : la place dans la file, 1 pour la tête.")
    others = [one["id"] for one in queue if one["id"] != moved]
    return {"after": others[:place - 1][-1] if place > 1 and others else None}


def returning(one: dict) -> str:
    return f" ({found})" if (found := words.returns(one)) else ""


def move(call: Call, given: dict, row: dict, role: dict) -> str:
    only(given, "move", "role", "id", "queue", "at")
    queue = given.get("queue") or row["queue"]
    need(queue in words.QUEUES, "queue : now ou later (une Nouvelle se range ainsi).")
    place = after(queues(call, role["name_key"])[queue], given.get("at"), row["id"])
    one = change(call, row, queue=queue, **place)
    placed = next(rank for rank, each in enumerate(queues(call, role["name_key"])[queue], 1) if each["id"] == row["id"])
    return f"{words.named(one)} rangée en {words.QUEUES[queue]}, place {placed}{returning(one)}."


def change(call: Call, row: dict, arrives: bool = False, **fields_: object) -> dict:
    wish = gestures.Change(given=frozenset(fields_), **fields_)
    return call.gesture(f"n° {row['id']}", lambda who: gestures.change(call.conn, who, row["id"], wish, row["version"]), arrives)


def update(call: Call, given: dict, row: dict) -> str:
    only(given, "update", "role", "id", "status", "result", *CHANGES, "assignee", "starred")
    alone = next((name for name in ("starred", "status", "assignee") if name in given), None)
    if alone:
        others = [name for name in (*CHANGES, "assignee", "status", "starred", "result")
                  if name in given and name != alone and (alone, name) != ("status", "result")]
        need(not others, f"{alone} : seul{' (avec result)' if alone == 'status' else ''} ; {', '.join(others)} dans un autre update.")
    if alone == "starred":
        need(given["starred"] is True, "starred : seulement true ; la personne seule retire l'étoile, sur le site.")
        return f"{words.named(change(call, row, starred=True))} étoilée : une priorité de la personne, en tête de maintenant jusqu'à ce qu'elle soit finie."
    if alone == "assignee":
        one = change(call, row, arrives=True, assignee=str(given["assignee"]).strip())
        return f"{words.named(one)} passée à {words.who(one['assignee'])} : elle l'a en Nouvelles."
    if alone == "status":
        return close(call, given["status"], str(given.get("result") or "").strip(), row)
    need("result" not in given, "result : avec status completed ou dropped.")
    found = fields(given, *CHANGES[:-1])
    if "blocking" in given:
        found["blocking"] = flag(given, "blocking")
    if "owner" in found and found["owner"] is None and row["owner"]:
        # La demande n'attend plus personne dehors : elle revient dans une file.
        found["queue"] = "now"
    need(found, "update : status, priority, due, reminders, ref, owner, blocking, starred ou assignee.")
    one = change(call, row, **found)
    return f"{words.named(one)} mise à jour{', de retour en maintenant' if 'queue' in found else ''}{returning(one)}."


def close(call: Call, status: object, result: str, row: dict) -> str:
    if status == "pending":
        one = call.gesture(f"n° {row['id']}", lambda who: gestures.reopen(call.conn, who, row["id"], result or "rouverte"), arrives=True)
        return f"{words.named(one)} rouverte : elle repart en Nouvelles chez {words.who(one['assignee'])}."
    if status not in STATUSES:
        raise Refusal("status : completed (faite), dropped (abandonnée ; ta demande chez un autre : retirée), pending (rouverte).")
    need(result, "result : ce qui est fait, avec le commit ou le lien." if status == "completed" else "result : pourquoi tu y renonces.")
    before = words.unread(threads.header(row), call.role)
    one = call.gesture(f"n° {row['id']}", lambda who: gestures.close(call.conn, who, row["id"], STATUSES[status], result, row["version"]))
    told = f" : {words.who(one['author'])} voit sa clôture en Nouvelles" if one["author"] and key(one["author"]) not in (call.me_key, PERSON) else ""
    rest = f" Il y restait {before} message(s) que tu n'as pas lu(s) : outil send, action read, id {one['id']}." if before else ""
    return f"{words.named(one)} {words.GESTURES[one['status']]}{told}.{rest}"
