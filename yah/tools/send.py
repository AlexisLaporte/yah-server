"""L'outil send : écrire à un autre rôle (une demande, une info, ou dans un fil), et lire ses fils."""
from .. import departures, gestures, members, settings, spread, threads
from ..mask import masked
from ..routes.sessions import snapshots
from ..rules import PERSON, key
from . import words
from .words import SUBJECT_MAX, plain
from .call import Call, action_of, fields, flag, need, only, step_fields, subject, text, told, whole

NAME = "send"
DESCRIPTION = (
    "Écrit à une autre session Claude Code, désignée par son rôle (l'identifiant de sa fiche, celui de l'annuaire), sur "
    "n'importe quelle machine, même fermée : yah le garde, et sa machine la rouvre pour une demande. kind dit ce que c'est : "
    "demande (un travail ; elle entre dans la liste de son porteur, qui la clôt avec un résultat que tu reçois ; blocking si tu ne peux plus "
    "avancer sans elle) ou info (à lire : elle ne réveille personne, son destinataire la voit à son prochain tour ; ce qui presse "
    "part en demande). reply_to écrit dans un fil existant (une réponse, une précision), sans kind ni to. "
    "subject : la ligne que l'annonce montre. Écris le message nu, sans en-tête « X → Y » ni signature : le mod dit qui "
    "l'envoie. Ce qui t'arrive s'annonce par une ligne, comme un tour ; action read (id, ou ids pour plusieurs) le lit et "
    "pose l'accusé. Tes demandes et leurs suites : l'outil task. Pour la personne : l'outil ask. À préférer à SendMessage "
    "dès que la destinataire peut être fermée.")
PARAMETERS = {
    "action": {"type": "string", "enum": ["send", "read"], "description": "Défaut : send"},
    "to": {"type": "string", "description": (
        "send : le rôle destinataire (ex. « atelier cto »), sans machine ; absent pour reply_to")},
    "to_group": {"type": "string", "description": "send, au lieu de to : un groupe ; une demande va alors à son manager"},
    "to_team": {"type": "string", "description": (
        "send, au lieu de to, pour le chef d'une équipe : une demande à tous ses rôles, en un geste ; chacun reçoit une étape, et tu n'as qu'un bilan, quand toutes "
        "sont closes. Avec subject, message et at_once")},
    "at_once": {"type": "number", "description": "send, avec to_team : combien de rôles y travaillent à la fois (défaut 3, 20 au plus) ; les autres attendent, et le suivant démarre dès qu'un finit"},
    "to_person": {"type": "string", "description": (
        "send, au lieu de to : une autre personne liée à la tienne, par son nom ; avec subject, message, due et rien d'autre. Rien ne part : ta personne "
        "relit et envoie, puis te rend la réponse")},
    "to_all": {"type": "boolean", "description": "send, au lieu de to : une info pour tous les rôles"},
    "kind": {"type": "string", "enum": ["demande", "info"], "description": (
        "send : demande (un travail, que son porteur clôt) ou info (à lire à son prochain tour)")},
    "subject": {"type": "string", "description": (
        "send : le sujet, en une ligne (120 caractères au plus), lisible sans le message")},
    "message": {"type": "string", "description": "send : le message, lisible sans le contexte de cette session"},
    "reply_to": {"type": "number", "description": (
        "send : écrit dans ce fil (son numéro, ou celui d'un de ses messages), sans kind ni to")},
    "blocking": {"type": "boolean", "description": "send, demande : tu ne peux plus avancer sans elle"},
    "priority": {"type": "string", "enum": ["P1", "P2", "P3"], "description": "send, demande : la priorité"},
    "about": {"type": "string", "description": (
        "send, demande : une clé courte et stable du sujet (minuscules, chiffres, « . » et « - », 40 au plus) ; yah refuse "
        "une seconde demande ouverte de toi sur le même")},
    "due": {"type": "string", "description": "send, demande : l'échéance, AAAA-MM-JJ ; seulement une date imposée de l'extérieur, pas une que tu supposes"},
    "ref": {"type": "string", "description": (
        "send, demande : le renvoi vers la source (URL https d'une issue, d'une page de documentation)")},
    "part_of": {"type": "number", "description": (
        "send, demande : le numéro de ta demande (ou d'une étape que tu portes) dont ce travail est une étape ; elle se suit là, sans "
        "t'interrompre quand elle est faite")},
    "starts_after": {"type": "number", "description": "send, avec part_of : l'étape à attendre ; elle démarre seule quand celle-là est faite"},
    "id": {"type": "number", "description": "read : le numéro du fil, ou d'un de ses messages"},
    "ids": {"type": "array", "items": {"type": "number"}, "description": "read : plusieurs numéros (50 au plus)"},
    "full": {"type": "boolean", "description": (
        "read : true pour revoir aussi les anciens messages, par pages, les derniers d'abord ; sinon, les seuls nouveaux pour ton rôle")},
    "before": {"type": "number", "description": "read, avec full : la page d'avant ce message, le repère que donne la réponse"},
}
# Un agent n'a pas l'extension : rien ne lui est annoncé.
AGENT_DESCRIPTION = (
    "Écrit à une autre session, désignée par son rôle : yah garde le message, et rouvre la session pour une demande. kind dit ce "
    "que c'est : demande (un travail ; elle entre dans la liste de son porteur, qui la clôt avec un résultat que tu liras ; blocking si tu ne peux "
    "plus avancer sans elle) ou info (à lire à son prochain tour). reply_to écrit dans un fil existant (une réponse, une précision), sans kind ni to. "
    "subject : la ligne qui l'annonce. Écris le message nu, sans en-tête ni signature : yah dit qui l'envoie. action read (id, ou "
    "ids pour plusieurs) lit ce qui t'est arrivé et pose l'accusé. Tes demandes et leurs suites : l'outil task. Pour la personne : "
    "l'outil ask.")
# Ce qui s'ajoute, et ce qui change, avec YAH_DELEGATES.
DELEGATES = ("Dans une demande, un message ne réveille que celui dont c'est le tour ; les autres le lisent à leur prochain tour. S'il te faut une réponse, donne le tour "
             "(outil task, turn).")
WITH_DELEGATES = {
    "to": ("send : le rôle destinataire (ex. « atelier cto »), sans machine. Avec reply_to : à qui tu t'adresses, parmi ceux qui suivent la demande "
           "(« personne » pour la tienne) ; lui seul l'a en Nouvelles, sans que rien soit caché aux autres"),
    "reply_to": "send : écrit dans ce fil (son numéro, ou celui d'un de ses messages), sans kind",
}
MAX_READ = 50
# Une page d'un fil relu en entier, en caractères ; plusieurs fils se la partagent.
PAGE = 12_000


def run(call: Call, given: dict) -> str:
    action = action_of(given, ("send", "read"), "send")
    if action == "read":
        only(given, action, "id", "ids", "full", "before")
        raws = given.get("ids", [given.get("id")])
        raws = raws.split(",") if isinstance(raws, str) else raws
        need(isinstance(raws, list) and 1 <= len(raws) <= MAX_READ, f"ids : 1 à {MAX_READ} numéros.")
        return read(call, [call.number(one, "ids" if "ids" in given else "id") for one in raws], flag(given, "full"), before_of(given))
    if "reply_to" in given:
        only(given, "send avec reply_to", "reply_to", "message", *(("to",) if settings.has_delegates() else ()))
        body = text(given, "message", "Il faut message : ce que tu écris dans le fil.")
        number = call.number(given["reply_to"], "reply_to")
        to = [str(given["to"]).strip().removeprefix("@")] if given.get("to") else None
        call.hold()
        one = call.gesture(f"fil n° {number}", lambda who: gestures.write(call.conn, who, number, body, None, to=to))
        readers = f"{words.who(to[0])} l'a" if to else "ses participants l'ont"
        return f"Écrit dans le fil n° {one['id']} « {words.clip(one['subject'], 80)} » : {readers} en Nouvelles."
    if "to_person" in given:
        return prepare(call, given)
    if "to_team" in given:
        return share(call, given)
    return write(call, given)


def prepare(call: Call, given: dict) -> str:
    """Une demande à une autre personne : elle attend, dans le commun, que celle de la session la relise. Écrite là en dernier : un refus annule tout."""
    only(given, "send avec to_person", "to_person", "subject", "message", "due")
    need(call.propose, "to_person : ce yah n'a qu'une personne ; pour la tienne, outil ask.")
    title, body = (masked(plain(one)) for one in (subject(given), text(given, "message", "Il faut message : ce que lira l'autre personne, sans le contexte de cette session.")))
    name, by = plain(str(given["to_person"])).strip(), " Elle vient d'un assistant : le nom de son rôle est déclaré, pas vérifié." if call.is_agent else ""
    call.hold()
    wish = gestures.Opening(kind="info", subject=words.clip(f"À relire avant l'envoi à {name} : {title}", SUBJECT_MAX), actor=PERSON,
                            text=f"J'ai préparé une demande à {name}. Rien n'est parti : relis-la, puis envoie-la ou non, sur {settings.origin()}/personnes{by}")
    call.gesture("envoi", lambda who: gestures.open_thread(call.conn, who, wish))
    with told("to_person"):
        found = call.propose(call.role, name, title, body, fields(given, "due").get("due"))
    return (f"Demande à {found} préparée, pas envoyée : ta personne la relit sur sa page « Entre vous », et l'envoie ou non. Elle te rendra la réponse, "
            "qui t'arrivera comme une demande.")


def share(call: Call, given: dict) -> str:
    """Une demande à toute une équipe, par son chef."""
    only(given, "send avec to_team", "to_team", "at_once", "kind", "subject", "message", "priority", "about", "due", "ref")
    need(given.get("kind", "demande") == "demande", "to_team : une demande ; une info va à un rôle, à un groupe ou à tous.")
    at_once = whole(given.get("at_once", 3))
    need(at_once and at_once <= spread.MOST_AT_ONCE, f"at_once : de 1 à {spread.MOST_AT_ONCE}.")
    wish = gestures.Opening(kind="demande", subject=subject(given), text=text(given, "message", "Il faut message : lisible sans le contexte de cette session."),
                            **fields(given, "priority", "about", "due", "ref"))
    steps: list[dict] = []

    def gesture(who):
        one, opened = spread.open_spread(call.conn, who, str(given["to_team"]).strip(), wish, at_once)
        steps.extend(opened)
        return one

    call.hold()
    one = call.gesture("envoi", gesture, arrives=True)
    names = [words.who(each["assignee_name"]) for each in steps]
    later = f" Ensuite, un à un : {', '.join(names[at_once:])}." if names[at_once:] else ""
    return (f"Demande n° {one['id']} confiée à l'équipe « {str(given['to_team']).strip()} », {len(names)} étape{'s' if len(names) > 1 else ''}. En « maintenant » chez "
            f"{', '.join(names[:at_once])}.{later} Rien à suivre : elle te revient quand toutes sont closes, avec le résultat de chacune. Qui n'est pas concerné clôt la "
            "sienne en le disant.")


def write(call: Call, given: dict) -> str:
    only(given, "send", "to", "to_group", "to_all", "kind", "subject", "message", "blocking", "priority", "about", "due", "ref", "part_of", "starts_after")
    need(given.get("kind") in ("info", "demande"), "kind : info (à lire) ou demande (un travail, que son porteur clôt).")
    to = destination(given)
    title = subject(given)
    body = text(given, "message", "Il faut message : lisible sans le contexte de cette session.")
    extra = [name for name in ("blocking", "priority", "about", "due", "ref", "part_of", "starts_after") if name in given]
    need(given["kind"] == "demande" or not extra, f"{', '.join(extra)} : seulement pour une demande ; une info n'a que to, subject et message.")
    wish = gestures.Opening(kind=given["kind"], subject=title, text=body, blocking=flag(given, "blocking"), **to,
                            **fields(given, "priority", "about", "due", "ref"), **step_fields(call, given))
    call.hold()
    one = call.gesture("envoi", lambda who: gestures.open_thread(call.conn, who, wish), arrives=True)
    if one["kind"] == "info":
        where = f"à {words.who(wish.actor)}" if wish.actor else f"au groupe « {wish.group} »" if wish.group else "à tous"
        return f"Info n° {one['id']} envoyée {where} : {'elle l\'a' if wish.actor else 'ses destinataires l\'ont'} en Nouvelles."
    if one["partOf"]:
        where = (f"elle démarrera seule après n° {one['startsAfter']}" if one["startsAfter"] else f"elle l'a en « maintenant »{woken(call.conn, one['assignee'])}")
        return (f"Étape n° {one['id']} ouverte chez {words.who(one['assignee'])}, dans n° {one['partOf']['id']} « {words.clip(one['partOf']['subject'], 80)} » : "
                f"{where}. Rien à suivre : {words.who(one['partOf']['assignee'])} sait quand toutes sont closes, ou si l'une est abandonnée ou en retard.")
    return (f"Demande n° {one['id']} ouverte chez {words.who(one['assignee'])} : elle l'a en « maintenant »{woken(call.conn, one['assignee'])}. "
            "Elle est dans ta vue J'attends ; sa réponse ou sa clôture t'arrive par une ligne.")


def destination(given: dict) -> dict:
    """Le destinataire, en champs de gestures.Opening."""
    named = [name for name in ("to", "to_group", "to_all") if given.get(name) not in (None, False)]
    need(len(named) == 1, "Il faut un destinataire : to (un rôle), to_group (un groupe : sa demande va à son manager) ou to_all (une info pour tous).")
    if named == ["to_all"]:
        need(given["kind"] == "info", "to_all : une info seulement ; une demande va à un rôle ou à un groupe.")
        return {"to_all": flag(given, "to_all")}
    if named == ["to_group"]:
        return {"group": str(given["to_group"]).strip()}
    role = str(given["to"]).strip().removeprefix("@")
    need("@" not in role, f"to : le rôle seul (« {role.split('@')[0]} »), sans machine : yah la trouve.")
    need(key(role) != PERSON, "Pour la personne : outil ask.")
    return {"actor": role}


def woken(conn, role: str) -> str:
    """Ce que le réveil fera pour le porteur : rouvrir sa dernière session, si une machine en connaît une."""
    known = [one for snap in snapshots(conn) for one in snap["sessions"] if one.get("role") and key(one["role"]) == key(role)]
    left = next((one["at"] for one in departures.listed(conn) if key(one["role"]) == key(role)), None)
    if left and not any(one["open"] or one["at"] > left for one in known):
        return " ; sa session a pris un autre rôle : rien ne le rouvrira tant qu'une session ne le reprend pas"
    if known:
        return ", et sa machine la rouvre si elle est fermée"
    return " ; aucune session de ce rôle n'est connue sur les machines : rien ne la rouvrira tant qu'une session ne prend pas ce rôle"


def before_of(given: dict) -> int | None:
    if given.get("before") is None:
        return None
    before = whole(given["before"])
    need(before and "ids" not in given and given.get("full", True) is True, "before : le numéro d'un message, avec id et full true.")
    return before


def read(call: Call, numbers: list[int], is_full: bool, before: int | None = None) -> str:
    """Les fils et leurs messages, puis l'accusé de chacun : leurs corps entrent dans le contexte avec cette réponse.
    Sauf `is_full`, les seuls messages nouveaux pour ce rôle. Un message nouveau est toujours montré : son accusé part avec lui."""
    call.hold()
    rows = threads.select(call.conn, "t.id IN (SELECT thread_id FROM thread_messages WHERE id = ANY(%s))", (numbers,), "t.id")
    found = threads.whole(call.conn, threads.readable(call.conn, call.chart, rows, call.me_key, call.is_agent))
    said = []
    for one in found:
        shown, rest = page(one, call.role, PAGE // len(found), before) if is_full else fresh(one, call.role)
        said.append(words.thread(one, call.now, call.author.machine, shown, rest))
        if outside := members.guests_of(call.conn, one["id"]):
            said.append(f"Lue aussi par {', '.join(each.name for each in outside)}, hors du groupe : ce que tu y écris lui est montré ; ni autre tâche, ni autre groupe, ni secret, ni client.")
        last = one["messages"][-1]["id"]
        call.gesture(f"n° {one['id']}", lambda who: gestures.read(call.conn, who, one["id"], last))
    known = {number for one in found for number in (one["id"], *(each["id"] for each in one["messages"]))}
    if missing := [number for number in numbers if number not in known]:
        said.append(f"Pas de fil lisible par cette session sous {', '.join(f'n° {number}' for number in missing)}.")
    return "\n\n".join(said)


def seen_by(one: dict, role: str) -> int:
    return next((reader["upTo"] for reader in one["readers"] if words.is_role(reader["actor"], role)), None) or 0


def page(one: dict, role: str, most: int, before: int | None) -> tuple[list[dict], str]:
    """Les derniers messages, ou ceux d'avant `before`, jusqu'à `most` caractères ; au moins un, et tous les nouveaux."""
    older = [each for each in one["messages"] if before is None or each["id"] < before]
    seen, size, start = seen_by(one, role), 0, len(older)
    while start and (start == len(older) or older[start - 1]["id"] > seen or size + len(older[start - 1]["text"] or "") <= most):
        start -= 1
        size += len(older[start]["text"] or "")
    # Ceux d'une page précédente sont déjà lus, sauf un nouveau, arrivé depuis.
    shown = older[start:] + [each for each in one["messages"] if before is not None and each["id"] >= before and each["id"] > seen]
    if not older:
        return shown, "Aucun message plus ancien."
    said = f"{start} message{'s' if start > 1 else ''} plus ancien{'s' if start > 1 else ''} : action read, id {one['id']}, full true, before {older[start]['id']}."
    return shown, said if start else ""


def fresh(one: dict, role: str) -> tuple[list[dict], str]:
    """Les messages à montrer (le dernier, s'il n'y a rien de nouveau), et la ligne qui dit ceux qu'on tait."""
    seen = seen_by(one, role)
    if not seen:
        return one["messages"], ""
    new = [each for each in one["messages"] if each["id"] > seen and not words.is_role(each["author"], role)]
    shown = new or one["messages"][-1:]
    hidden = len(one["messages"]) - len(shown)
    if not hidden:
        return shown, ""
    what = "messages plus anciens, déjà lus ou de toi" if hidden > 1 else "message plus ancien, déjà lu ou de toi"
    return shown, f"{hidden} {what} : action read, id {one['id']}, full true."
