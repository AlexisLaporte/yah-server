"""L'outil ask : ce qu'une session veut de la personne sans s'arrêter, une question ou une info."""
from .. import gestures, threads
from ..rules import PERSON, is_line
from . import words
from .call import Call, action_of, fields, flag, need, only, subject, text

NAME = "ask"
DESCRIPTION = (
    "Ce que tu veux de la personne sans t'arrêter : une question qui peut attendre (ask, avec les 2 ou 3 réponses que tu "
    "proposes, la recommandée d'abord ; blocking si tu ne peux plus avancer sans elle), ou ce qu'elle doit lire et n'a sans "
    "doute pas vu (tell). Affiché dans un bandeau au-dessus de son invite et sur sa page /boite (téléphone compris) jusqu'à "
    "ce qu'elle y réponde, d'un côté ou de l'autre ; sa réponse t'arrive comme un tour. Une question ne se pose qu'une fois "
    ": about, une clé stable de son sujet, fait refuser par yah une seconde question ouverte sur le même sujet. Urgent, ou "
    "tu ne peux plus avancer sans elle : AskUserQuestion. Demande l'accord pour maintenant : ne propose un autre jour que si un tiers l'impose. Une tâche qui "
    "attend sa réponse : l'outil task, update, when, avec le numéro de la question. Tes tâches : l'outil task. Pour une autre session : l'outil send. "
    "close : retirer une question qui n'a plus lieu d'être ; list : ce qui l'attend de toi.")
PARAMETERS = {
    "action": {"type": "string", "enum": ["ask", "tell", "close", "list"], "description": "Défaut : list"},
    "subject": {"type": "string", "description": "ask, tell : le sujet, en une ligne"},
    "text": {"type": "string", "description": (
        "Lu par la personne hors contexte, au-dessus de son invite : des mots qu'elle comprend sans le fil, sans jargon. ask "
        ": ta question ; tell : ce qu'elle doit lire ; close : pourquoi, si utile")},
    "options": {"type": "array", "items": {"type": "string"}, "description": (
        "ask : 2 ou 3 réponses courtes (80 caractères au plus), la recommandée d'abord")},
    "about": {"type": "string", "description": (
        "ask : une clé courte et stable du sujet (ex. « mise-en-ligne-0.63 » ; minuscules, chiffres, « . » et « - », 40 au "
        "plus)")},
    "blocking": {"type": "boolean", "description": "ask : tu ne peux plus avancer sans sa réponse"},
    "priority": {"type": "string", "enum": ["P1", "P2", "P3"], "description": "ask : la priorité"},
    "id": {"type": "number", "description": "close : le numéro"},
}
MAX_OPTION = 80


def run(call: Call, given: dict) -> str:
    action = action_of(given, ("ask", "tell", "close", "list"), "list")
    if action == "list":
        only(given, action)
        return waiting(call)
    if action == "close":
        only(given, action, "id", "text")
        return withdraw(call, call.number(given.get("id")), str(given.get("text") or "").strip())
    is_ask = action == "ask"
    only(given, action, "subject", "text", *(("options", "about", "blocking", "priority") if is_ask else ()))
    title = subject(given)
    body = text(given, "text", f"Il faut text : {'ta question' if is_ask else 'ce qu\'elle doit lire'}, en mots qu'elle comprend sans le fil.")
    more = {"options": options(given.get("options")), "blocking": flag(given, "blocking"), **fields(given, "priority", "about")} if is_ask else {}
    wish = gestures.Opening(kind="demande" if is_ask else "info", subject=title, text=body, actor=PERSON, **more)
    call.hold()
    one = call.gesture("question" if is_ask else "info", lambda who: gestures.open_thread(call.conn, who, wish), arrives=is_ask)
    if is_ask:
        return (f"Question n° {one['id']} posée : au-dessus de son invite et sur sa page /boite (téléphone compris). "
                "Elle y répond quand elle veut ; continue ton travail.")
    return f"Info n° {one['id']} affichée au-dessus de son invite et sur sa page /boite, jusqu'à ce qu'elle la lise."


def options(raw: object) -> list[str]:
    # Sur une ligne : une réponse proposée ne peut pas en ouvrir une seconde, qui passerait pour un autre message.
    found = [" ".join(words.plain(str(one)).split()) for one in raw] if isinstance(raw, list) else []
    need(2 <= len(found) <= 3 and len(set(found)) == len(found) and all(is_line(one, MAX_OPTION) for one in found),
         f"options : 2 ou 3 réponses distinctes de {MAX_OPTION} caractères au plus, la recommandée d'abord (le texte libre est ajouté d'office).")
    return found


def waiting(call: Call) -> str:
    """Ce que ce rôle a posé à la personne et qui vit encore : ses questions ouvertes, ses infos non lues."""
    rows = threads.select(call.conn, f"t.author_key = %s AND t.channel <> 'invite' AND t.dest_key = '{PERSON}' AND {threads.LIVE}",
                          (call.me_key,), "t.id")
    found = [one for one in map(threads.header, rows) if one["status"] == "ouverte" or words.unread(one, PERSON)]
    return "\n".join(f"n° {one['id']} {'question' if one['kind'] == 'demande' else 'info'} « {words.clip(one['subject'], words.SUBJECT_MAX)} », "
                     f"{words.age(one['at'], call.now)}" for one in found) or "Rien de toi n'attend la personne."


def withdraw(call: Call, number: int, why: str) -> str:
    call.hold()
    row = call.thread(number)
    need(row["kind"] == "demande", "Une info ne se retire pas : elle quitte le bandeau quand la personne la lit.")
    one = call.gesture(f"n° {row['id']}", lambda who: gestures.close(
        call.conn, who, row["id"], "abandonnee", why or "retirée par la session", row["version"]))
    return f"Question {words.named(one)} retirée du bandeau et de sa page /boite."
