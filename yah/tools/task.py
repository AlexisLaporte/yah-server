"""L'outil task : les demandes que le rôle porte et celles qu'il attend, en quatre vues ; les placer, les passer, les clore."""
import re
from datetime import datetime, time, timedelta

from .. import gestures, history, settings, threads, turns
from ..rules import PERSON, is_line, key, ms
from . import words
from .ask import MAX_OPTION
from .call import Call, Refusal, action_of, day, fields, flag, need, only, step_fields, subject, whole
from .send import read

NAME = "task"
DESCRIPTION = (
    "Les demandes que ton rôle porte, et celles qu'il attend, en quatre vues (list) : Nouvelles (ce que tu n'as pas "
    "lu), Maintenant (dans l'ordre, la première que tu as lue en cours ; une demande reçue y arrive seule, « à lire » jusqu'à ce que tu la "
    "lises, une P1 ou une bloquante juste après celle en cours ; les priorités de la personne, ★, en tête), "
    "Plus tard (à une date, ou quand ce qu'elle attend est clos : elle revient seule), J'attends (tes demandes chez un autre). "
    "Chaque tâche dit quand la faire (when). NOW est la réponse normale : tu la fais dans cette session, à la suite. Tu travailles en minutes, pas en "
    "jours : une date proposée par quelqu'un est le plus tard où il l'attend, pas le jour où commencer. Si elle attend une demande chez un autre rôle, ou "
    "une question posée à la personne, donne son numéro (when « n° 1234 ») : yah te la ramène dès que c'est clos. Ne choisis une date que si commencer "
    "aujourd'hui est impossible, et dis pourquoi (why). Changer une place : move (at). Un travail qui dure : découpe-le en tâches à toi (create), à l'impératif et dans tes mots. "
    "Un travail partagé : découpe ta demande en étapes (part_of), une par rôle, au lieu d'en ouvrir une autre pour les suivre ; tu sais seule quand toutes sont closes. "
    "Clore : update, status completed avec result (ce qui est fait, avec le commit ou le lien), ou dropped avec la raison ; "
    "une demande reçue, sa clôture arrive à son auteur ; la tienne chez un autre, dropped la retire. Passer à un autre rôle "
    ": update, assignee. Chaque message que la personne tape devient une demande en maintenant, close seule à la fin du tour "
    "qui y répond. Un engagement suivi ailleurs (une issue) : ref. Une demande que tu suis pour une personne extérieure : "
    "owner (dans J'attends). get lit un fil. archive cherche dans ce qui est fini, demandes closes et infos, où ton rôle a "
    "pris part (q, since, until) ; sa réponse dit comment lire un échange entier et avoir la suite. Manager : role, pour un "
    "rôle sous toi. Ce que tu attends de la personne : l'outil ask. Une session sans rôle garde une liste sur son poste.")
# Ce qui s'ajoute, et ce qui change, avec YAH_DELEGATES.
DELEGATES = ("Une demande a un responsable, qui en répond, et un délégué, qui la fait. Le délégué la clôt lui-même quand c'est son tour ; s'il lui faut une réponse, il rend le tour "
             "(turn) au lieu de clore ou d'attendre, et le retrouve avec elle. Ne renvoie une tâche à la personne que pour une question nouvelle, ou un geste qu'elle seule peut "
             "faire, jamais pour dire où tu en es. Si elle t'a répondu dans la conversation, ou si ta question ne sert plus, reprends la tâche (turn, à ton propre nom) au lieu "
             "de la lui laisser.")
WITH_DELEGATES = {"turn": (
    "update : donne le tour, avec result : ta part, et ce que tu attends. À un humain (« personne » pour la tienne, ou quelqu'un de ton groupe), ou au rôle qui t'a confié la "
    "demande. Tu en restes le délégué : sa réponse te rend le tour, et tu la clos. S'il n'a rien à y faire avant un jour précis (un rendez-vous), donne ce jour avec when : elle "
    "ne lui est montrée comme à faire que ce matin-là.")}
# Fermés tant que YAH_HUMANS est absent.
WITH_HUMANS = {"turn", "options"}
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
    "when": {"type": "string", "description": (
        "create (défaut NOW), update : quand la faire. NOW ; ou le numéro de ce qu'elle attend (« n° 1234 » : une demande, une étape, une question à la "
        "personne) ; ou une date AAAA-MM-JJ, avec why")},
    "why": {"type": "string", "description": "create, update, avec une date : pourquoi commencer aujourd'hui est impossible, en une ligne que la personne comprend"},
    "at": {"type": "number", "description": (
        "create, move : la place dans sa file, 1 pour la tête (maintenant : la demande en cours) ; absente, au bout")},
    "priority": {"type": "string", "enum": ["P1", "P2", "P3", ""], "description": (
        "create, update : la priorité (vide la retire)")},
    "due": {"type": "string", "description": (
        "create, update : l'échéance, AAAA-MM-JJ (vide la retire) ; seulement une date imposée de l'extérieur, jamais une que tu te donnes")},
    "ref": {"type": "string", "description": (
        "create, update : le renvoi vers la source (URL https d'une issue GitHub, d'une page de documentation), au lieu d'en "
        "recopier le contenu (vide le retire)")},
    "owner": {"type": "string", "description": "create, update : la personne extérieure pour qui tu la suis (vide le retire)"},
    "assignee": {"type": "string", "description": "update : passe la demande à ce rôle (elle y arrive en « maintenant »)"},
    "turn": {"type": "string", "description": (
        "update : donne le tour à un humain (« personne » pour la tienne, ou quelqu'un de ton groupe), avec result : ta part, et ce que tu attends de lui. Vous la portez "
        "alors à deux ; sa réponse te la rend, et lui seul la clôt. S'il n'a rien à y faire avant un jour précis (un rendez-vous), donne ce jour avec when : elle ne "
        "lui est montrée comme à faire que ce matin-là.")},
    "options": {"type": "array", "items": {"type": "string"}, "description": (
        "update, avec turn : 1 à 3 réponses courtes (80 caractères au plus) qu'il choisit en un clic, la recommandée d'abord ; son choix te rend le tour avec ce "
        "texte. « C'est fait » et le texte libre sont toujours là en plus")},
    "blocking": {"type": "boolean", "description": "update, ta demande chez un autre : tu ne peux plus avancer sans elle"},
    "part_of": {"type": "number", "description": (
        "create, update : la demande dont celle-ci est une étape (0 l'en sort) ; une étape chez un autre rôle s'ouvre par send")},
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
CHANGES = ("priority", "due", "ref", "owner", "blocking")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
NUMBER = re.compile(r"(?:n\s*°?\s*)?(\d+)", re.IGNORECASE)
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
        parts.append(f"Nouvelles ({words.counted_news(views['news'])}) — les lire : outil send, action read :\n"
                     + "\n".join(f"— {words.news_line(one, name)}" for one in views["news"]))

    def ranked(rows: list[dict]) -> str:
        return "\n".join(f"{rank}. {words.task_line(one, name, call.now)}" for rank, one in enumerate(rows, 1))
    doing = threads.current(views["now"])
    said = "" if doing is None else ", la première en cours" if doing is views["now"][0] else f", en cours : n° {doing['id']}"
    parts.append(f"Maintenant (dans l'ordre{said}) :\n{ranked(views['now'])}" if views["now"] else "Maintenant : rien.")
    held, idle = ([one for one in views["later"] if has_reason(one) is wanted] for wanted in (True, False))
    if idle:
        parts.append(f"Plus tard, sans dire ce qu'elles attendent (fais-les après « maintenant », ou dis-le : update, when) :\n{ranked(idle)}")
    if held:
        parts.append(f"Plus tard :\n{ranked(held)}")
    if views["waiting"]:
        parts.append("J'attends :\n" + "\n".join(words.waiting_line(one, name, call.now) for one in views["waiting"]))
    return "\n\n".join(parts)


def has_reason(one: dict) -> bool:
    """Une demande en « plus tard » dit-elle ce qu'elle attend : une étape, ou ce que la session en a écrit ?"""
    return bool(one["waitingFor"] or one["startsAfter"])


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


def planned(call: Call, given: dict) -> dict:
    """Ce que `when` change d'une demande : sa file, sa date et sa raison, ou le numéro qu'elle attend ; rien s'il n'est pas donné."""
    raw = str(given.get("when") or "").strip()
    need(raw or not given.get("why"), "why : avec when, une date.")
    if not raw:
        return {}
    if raw.upper() == "NOW":
        return {"queue": "now", "reminders": []}
    if DATE.fullmatch(raw):
        need(given.get("why"), "why : pourquoi commencer aujourd'hui est impossible ; sinon, when NOW.")
        return {"queue": "later", "reminders": [day(raw, "when")], **fields({"waiting_for": given["why"]}, "waiting_for")}
    number = NUMBER.fullmatch(raw)
    need(number, "when : NOW, le numéro de ce qu'elle attend (« n° 1234 »), ou une date AAAA-MM-JJ avec why.")
    return {"starts_after": call.number(number[1], "when")}


def create(call: Call, given: dict) -> str:
    only(given, "create", "role", "subject", "description", "when", "why", "at", "priority", "due", "ref", "owner", "part_of")
    need(not given.get("role") or words.is_role(call.role, str(given["role"])),
         "create : une demande à un autre rôle part par l'outil send, kind « demande ».")
    title, found, plan = subject(given), fields(given, "priority", "due", "ref", "owner"), planned(call, given)
    owner = found.get("owner")
    if owner:
        # Elle attend une personne extérieure, dans aucune file ; une date dit quand la relancer.
        need("at" not in given and "starts_after" not in plan, "owner : la demande attend une personne extérieure ; when : seulement une date, pour la relancer.")
        plan = {"reminders": plan.get("reminders", [])}
    queue = None if owner else plan.get("queue", "now")
    call.hold()
    place = {} if owner or "starts_after" in plan else after(queues(call, call.me_key)[queue], given.get("at"))
    wish = gestures.Opening(kind="demande", subject=title, text=str(given.get("description") or "").strip() or None, actor=call.role,
                            is_placed=bool(place), **{**step_fields(call, given), **place, **found, "queue": queue, **plan})
    one = call.gesture("création", lambda who: gestures.open_thread(call.conn, who, wish))
    where = f", portée pour {owner} (dans J'attends)" if owner else f" en {words.QUEUES[one['queue']]}"
    said = ", ".join(filter(None, [words.step_of(one), words.waits(one)]))
    return f"Tâche n° {one['id']} créée{where}{said and f', {said}'}{returning(one)}."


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
    only(given, "move", "role", "id", "at")
    queue = row["queue"]
    need(queue in words.QUEUES, "move : cette demande n'est dans aucune file.")
    one = change(call, row, queue=queue, **after(queues(call, role["name_key"])[queue], given.get("at"), row["id"]))
    placed = next(rank for rank, each in enumerate(queues(call, role["name_key"])[queue], 1) if each["id"] == row["id"])
    return f"{words.named(one)} rangée en {words.QUEUES[queue]}, place {placed}{returning(one)}."


def change(call: Call, row: dict, arrives: bool = False, **fields_: object) -> dict:
    wish = gestures.Change(given=frozenset(fields_), **fields_)
    return call.gesture(f"n° {row['id']}", lambda who: gestures.change(call.conn, who, row["id"], wish, row["version"]), arrives)


def offers(raw: object) -> list[str]:
    found = [" ".join(words.plain(str(one)).split()) for one in raw] if isinstance(raw, list) else []
    need(1 <= len(found) <= 3 and len(set(found)) == len(found) and all(is_line(one, MAX_OPTION) for one in found),
         f"options : 1 à 3 réponses distinctes de {MAX_OPTION} caractères au plus, la recommandée d'abord.")
    return found


def update(call: Call, given: dict, row: dict) -> str:
    only(given, "update", "role", "id", "status", "result", *CHANGES, "when", "why", "assignee", "starred", "part_of", "turn", "options")
    alone = next((name for name in ("starred", "status", "assignee", "turn") if name in given), None)
    if stepped := step_fields(call, given):
        need(not given.keys() - {"action", "role", "id", "part_of"}, "part_of : le reste dans un autre update.")
        one = change(call, row, **stepped)
        return f"{words.named(one)} : {words.step_of(one) or 'demande à part'}."
    if alone:
        others = [name for name in (*CHANGES, "when", "why", "assignee", "status", "starred", "turn", "result", "options")
                  if name in given and name != alone and (alone, name) not in (("status", "result"), ("turn", "result"), ("turn", "options"), ("turn", "when"), ("turn", "why"))]
        need(not others, f"{alone} : seul{' (avec result)' if alone in ('status', 'turn') else ''} ; {', '.join(others)} dans un autre update.")
    if alone == "starred":
        need(given["starred"] is True, "starred : seulement true ; la personne seule retire l'étoile, sur le site.")
        return f"{words.named(change(call, row, starred=True))} étoilée : une priorité de la personne, en tête de maintenant jusqu'à ce qu'elle soit finie."
    if alone == "turn":
        said = str(given.get("result") or "").strip()
        need(said, "turn : avec result, ta part et ce que tu attends de lui.")
        if row["assignee_key"] == PERSON and settings.has_delegates() and words.is_role(call.role, str(given["turn"])):
            need("options" not in given and "when" not in given, "turn, à ton propre nom : avec result seulement, pourquoi tu n'attends plus sa réponse.")
            has_written = turns.has_written(call.conn, row["id"])
            one = call.gesture(f"n° {row['id']}", lambda who: turns.take_back(call.conn, who, row["id"], said, row["version"]), arrives=True)
            return (f"{words.named(one)} : tu as repris le tour, elle n'est plus chez la personne. "
                    + ("Elle a écrit dans ce fil depuis ta question, sans rendre le tour : tiens-en compte." if has_written else
                       "Aucune réponse d'elle dans ce fil : ne lis pas cette reprise comme un accord."))
        offered = offers(given["options"]) if "options" in given else None
        on = day(given["when"], "when") if str(given.get("when") or "").strip().upper() not in ("", "NOW") else None
        one = call.gesture(f"n° {row['id']}", lambda who: turns.give(call.conn, who, row["id"], str(given["turn"]).strip(), said, row["version"], offered, on), arrives=True)
        if on is not None:
            return f"{words.named(one)} : le tour est à {words.who(one['assignee'])}, le {words.day(one['returnsOn'])}. D'ici là elle est annoncée une fois, puis rangée. Elle est dans J'attends."
        return (f"{words.named(one)} : le tour est à {words.who(one['assignee'])}, qui la clôt ou te la rend. Elle est dans J'attends."
                + ("" if offered else " Sans réponse proposée, il doit écrire la sienne : la prochaine fois, donne-lui 1 à 3 réponses à choisir (options)."))
    need("options" not in given, "options : avec turn.")
    if alone == "assignee":
        one = change(call, row, arrives=True, assignee=str(given["assignee"]).strip())
        if one["startsAfter"] and one["assignee"] == PERSON:
            return f"{words.named(one)} passée à la personne : elle ne la verra qu'une fois n° {one['startsAfter']} close."
        return f"{words.named(one)} passée à {words.who(one['assignee'])} : elle l'a en {'Nouvelles' if one['assignee'] == PERSON else 'maintenant'}."
    if alone == "status":
        return close(call, given["status"], str(given.get("result") or "").strip(), row)
    need("result" not in given, "result : avec status completed ou dropped.")
    found, plan = fields(given, *CHANGES[:-1]), planned(call, given)
    if "blocking" in given:
        found["blocking"] = flag(given, "blocking")
    need(found or plan, "update : status, when, priority, due, ref, owner, blocking, starred ou assignee.")
    owner = found.get("owner", row["owner"])
    if owner:
        need(not plan or plan.get("queue") == "later", f"when : la demande attend « {owner} » ; une date pour la relancer, ou owner vide pour la reprendre.")
        plan = {"reminders": plan["reminders"]} if plan else {}
    elif row["owner"] and not plan:
        # La demande n'attend plus personne dehors : elle revient dans une file.
        plan = {"queue": "now"}
    awaited = plan.pop("starts_after", None)
    if awaited is not None and row["owner"]:
        plan["queue"] = "now"
    one = change(call, row, **found, **plan) if found or plan else threads.header(row)
    if awaited is not None:
        one = change(call, threads.one(call.conn, row["id"]), starts_after=awaited)
    where = f", en {words.QUEUES[one['queue']]}" if one["queue"] and (plan or awaited is not None) else ""
    return f"{words.named(one)} mise à jour{where}{', ' + words.waits(one) if one['startsAfter'] else ''}{returning(one)}."


def close(call: Call, status: object, result: str, row: dict) -> str:
    if status == "pending":
        one = call.gesture(f"n° {row['id']}", lambda who: gestures.reopen(call.conn, who, row["id"], result or "rouverte"), arrives=True)
        return f"{words.named(one)} rouverte : elle revient en {'Nouvelles' if one['assignee'] == PERSON else 'maintenant'} chez {words.who(one['assignee'])}."
    if status not in STATUSES:
        raise Refusal("status : completed (faite), dropped (abandonnée ; ta demande chez un autre : retirée), pending (rouverte).")
    need(result, "result : ce qui est fait, avec le commit ou le lien." if status == "completed" else "result : pourquoi tu y renonces.")
    before = words.unread(threads.header(row), call.role)
    one = call.gesture(f"n° {row['id']}", lambda who: gestures.close(call.conn, who, row["id"], STATUSES[status], result, row["version"]))
    if one["partOf"] and not one["blocking"] and one["status"] == "faite":
        rest = f" Il y restait {before} message(s) que tu n'as pas lu(s) : outil send, action read, id {one['id']}." if before else ""
        return f"{words.named(one)} faite : {words.step_of(one)}, qui montre son résultat. Pas de message en plus à écrire.{rest}"
    told = f" : {words.who(one['author'])} voit sa clôture en Nouvelles" if one["author"] and key(one["author"]) not in (key(call.role), PERSON) else ""
    rest = f" Il y restait {before} message(s) que tu n'as pas lu(s) : outil send, action read, id {one['id']}." if before else ""
    return f"{words.named(one)} {words.GESTURES[one['status']]}{told}.{rest}"
