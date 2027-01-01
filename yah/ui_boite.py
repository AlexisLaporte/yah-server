"""Le rendu HTML d'une demande et de ses gestes (routes/boite.py) : mêmes règles que ui.py, tout est
échappé, aucun script ; noms et signes : docs/lexique.md."""
import re
from datetime import timedelta

from . import agenda, settings
from .rules import PERSON
from .threads import is_asked, is_hers
from .ui import actor, ago, esc, lasting, note, number, shell

STATUS_LABELS = {"ouverte": "ouverte", "faite": "faite", "abandonnee": "abandonnée"}
QUEUES = {"now": "maintenant", "later": "plus tard"}


def kind_of(one: dict) -> str:
    if not is_hers(one):
        return "Message"
    return "À faire" if is_task(one) else "À décider"


def is_task(one: dict) -> bool:
    """La même règle que « Pour moi » (awaiting.is_decision)."""
    return not one["options"] or one["partner"] is not None


def sign_of(one: dict) -> str:
    """Ce qui attend une réponse ressort (safran, rouge), le reste est neutre."""
    if not is_asked(one):
        return "off"
    return "fail" if one["blocking"] else "wait"


def arranged(detail: dict) -> str:
    """Un rangement : l'étoile, ou ce qu'un autre que le porteur a changé."""
    if detail.keys() & {"reminder", "done", "stuck", "late"}:
        # Son texte le dit.
        return ""
    if "starred" in detail:
        return "marquée d'une étoile" if detail["starred"] else "étoile retirée"
    queue = f"« {QUEUES[detail['queue']]} »" if detail.get("queue") else ""
    said = [f"rangée en {queue}" if queue else ""]
    if "priority" in detail:
        said.append("marquée urgente" if detail["priority"] == "P1" else "non urgente")
    if "due" in detail:
        said.append(f"échéance {day(detail['due']) if detail['due'] else 'retirée'}")
    if "reminders" in detail:
        said.append(f"rappels : {', '.join(map(day, detail['reminders']))}" if detail["reminders"] else "rappels retirés")
    return ", ".join(filter(None, said))


def day(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}"


def gesture_of(one: dict) -> str:
    """Ce qu'a fait un message qui est un geste."""
    detail = one["detail"] or {}
    return {"message": "", "passee": f"passée de {detail.get('from')} à {detail.get('to')}",
            "rangee": "relance" if detail.get("nudge") else arranged(detail), "faite": "close : faite",
            "abandonnee": "close : abandonnée", "rouverte": "rouverte"}[one["kind"]]


def with_own_links(text: str) -> str:
    """Le texte échappé ; seules les adresses de yah même s'ouvrent d'un appui, jamais celle d'ailleurs qu'un agent aurait écrite."""
    return re.sub(rf"{re.escape(esc(settings.origin()))}/(?:[\w\-./?=%]|&amp;)*[\w\-/=%]", lambda found: f'<a href="{found[0]}" style="text-decoration: underline">{found[0]}</a>', esc(text))


def said(one: dict, is_first: bool) -> str:
    """Un message du fil ; l'auteur et l'heure du premier sont dans l'en-tête de la page."""
    who = "yah" if one["author"] is None and one["channel"] in ("conversion", "rappel", "etapes") else actor(one["author"])
    meta = "" if is_first else (f'<p class="small muted" style="margin: 0 0 4px">'
                                f'{esc(" · ".join(filter(None, (who, gesture_of(one), ago(one["at"])))))}</p>')
    text = (f'<div style="white-space: pre-wrap; overflow-wrap: anywhere; font-size: 15px; line-height: 1.6">{with_own_links(one["text"])}</div>'
            if one["text"] else "")
    line = "" if is_first else ' style="border-top: 1px solid var(--hair); padding-top: 12px"'
    return f"<div{line}>{meta}{text}</div>"


STYLE = """
.task { display: flex; flex-direction: column; gap: 28px; } .task > div, .task > aside { display: flex; flex-direction: column; gap: 20px; min-width: 0; }
.task > aside { border-top: 1px solid var(--bd); padding-top: 20px; } .task .when { padding: 0; border: 0; }
.halted { display: flex; flex-direction: column; gap: 12px; align-items: flex-start; padding: 14px 18px; border-radius: 16px; background: var(--card); } .halted p { margin: 0; }
@media (min-width: 1000px) { .task { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 48px; align-items: start; } .task > aside { border-top: 0; padding-top: 0; }
  .task .dates { flex-direction: column; } .task .dates > div { flex: none; } }
"""


def halted(one: dict, since: int) -> str:
    """Son agent a commencé sans finir, et n'y travaille plus : elle peut le relancer."""
    return (f'<div class="halted"><p><b>{esc(one["assignee"])}</b> n\'y travaille plus depuis {lasting(since)}. Tu n\'as rien à faire, sauf si tu veux le relancer.</p>'
            f'<form method="post" action="/demande/{one["id"]}/relancer" style="margin: 0"><button class="btn primary" type="submit" style="min-height: 44px">Relancer</button></form></div>')


def thread_page(person, one: dict, message: str = "", draft: str = "", trail: str = "", facts: str = "", steps: str = "", side: str = "", style: str = "",
                stopped_since: int | None = None) -> str:
    """Un fil avec ses messages, et ce que la personne peut y faire : écrire, dans toute demande ouverte.
    `one["guest"]` : l'humain d'un groupe qui la porte, seul ou à deux, et lira ce qu'elle écrit.
    Le texte d'abord, et de quoi répondre ; ce qui la règle est à côté, ou dessous sur un téléphone (`side`, avec son `style`).
    `trail` : d'où l'on vient, sinon « Pour moi » ; `facts` : où en est la demande (ui_demands) ; `steps` : ses étapes (ui_steps) ;
    `stopped_since` : depuis quand son agent n'y travaille plus."""
    page = "equipe" if trail else "boite"
    asked, sign, is_put_off = is_hers(one), sign_of(one), is_hers(one) and not is_asked(one)
    state = f"rangée jusqu'au {day(one['returnsOn'])}" if is_put_off else ", ".join(filter(None, ("" if is_task(one) else "attend ta réponse", "arrêté sans toi" if one["blocking"] else ""))) if asked else STATUS_LABELS.get(one["status"], "")
    label = " · ".join(filter(None, (kind_of(one) if asked or one["kind"] == "info" else "Demande", state)))
    chip = (f'<span class="chip {sign if asked else "idle"}"><span class="dot {sign}" aria-hidden="true"></span>{esc(label)}</span>')
    first, *rest = one["messages"]
    where = f' · {first["machine"]}' if first["machine"] else ""
    head = (f'{trail or "<nav class=\"crumbs\"><a href=\"/a-faire\">‹ Pour moi</a></nav>"}'
            f'<div style="display: flex; flex-direction: column; gap: 8px; align-items: flex-start">{chip}'
            f'<h1>{esc(one["subject"])}</h1><p class="small muted" style="margin: 0">'
            f'{number(one)} · {esc(actor(one["author"]))}{esc(where)} · {esc(ago(one["at"]))}</p>'
            f'{f"<p class=\"small muted\" style=\"margin: 0\">{facts}</p>" if facts else ""}</div>{message}'
            f'{halted(one, stopped_since) if stopped_since else ""}{said(first, True)}{steps}{"".join(said(m, False) for m in rest)}')
    action, seen = f"/boite/{one['id']}", f'<input type="hidden" name="upTo" value="{one["last"]["id"]}">'
    title = f"{one['subject']} · yah"
    if one["guest"]:
        head += f'<p class="note" role="note">{esc(one["guest"])} lira ce que tu écris ici.</p>'
    unread = any(r["unread"] for r in one["readers"] if r["actor"] == PERSON)
    if not asked:
        read = (f'<form method="post" action="{action}/lu" style="margin: 0">{seen}'
                f'<button class="btn primary" type="submit">Marquer lu</button></form>') if unread else ""
        write = ""
        if (gesture := gesture_left(one)) is not None:
            path, label, button = gesture
            write = field(person, action, seen, draft, label,
                          f'<button class="btn" type="submit" formaction="{action}/{path}">{button}</button>' + (closing(one, action) if one["partner"] == PERSON else ""))
        return framed(title, person, head + read + write, page, side, style)
    choices = "".join(
        f'<form method="post" action="{action}/reponse" style="margin: 0">{seen}<input type="hidden" name="choice" value="{rank}">'
        f'<button class="btn block{" primary" if rank == 0 else ""}" type="submit">{esc(option)}</button></form>'
        for rank, option in enumerate(one["options"] or []))
    finished = (f'<form method="post" action="{action}/fini" style="margin: 0">{seen}<button class="btn{"" if choices else " primary"} block" type="submit">'
                f'C\'est fait</button></form>') if is_task(one) else ""
    if one.get("canHandOver"):
        finished += (f'<form method="post" action="{action}/rendre" style="margin: 0">{seen}<button class="btn block" type="submit">Non, fais-le toi</button></form>')
    finished += put_off_form(one, action, seen, is_put_off)
    body = (head + (f'<section style="display: flex; flex-direction: column; gap: 10px"><h2 class="label">Choisir</h2>'
                    f'{choices}</section>' if choices else "")
            + finished + field(person, action, seen, draft, "Ou répondre librement" if choices else f"Ou répondre à {actor(one['partner'])}, qui la reprend" if one["partner"] else "Ou répondre, ce qui la clôt",
                    f'<button class="btn" type="submit">Envoyer la réponse</button>'
                    f'<button class="btn" type="submit" formaction="{action}/message">Demander une précision</button>')
            + f'<details style="border-top: 1px solid var(--hair)"><summary><span class="small muted">Autres gestes ›</span></summary>'
            f'<form method="post" action="{action}/close" style="margin: 0 0 8px">{seen}'
            f'<button class="btn danger" type="submit">Fermer sans répondre</button></form></details>')
    return framed(title, person, body, "boite", side, style)


def put_off_form(one: dict, action: str, seen: str, is_put_off: bool) -> str:
    """Rien à y faire avant un jour : son échéance si elle est à venir, ou celui qu'elle choisit."""
    today = agenda.today()

    def form(inside: str) -> str:
        return f'<form method="post" action="{action}/ranger" style="margin: 0; display: flex; gap: 8px; flex-wrap: wrap; align-items: center">{seen}{inside}</form>'
    if is_put_off:
        return form('<button class="btn block" type="submit">Ramener maintenant</button>')
    if one["due"] and one["due"] > today.isoformat():
        return form(f'<input type="hidden" name="until" value="{one["due"]}"><button class="btn block" type="submit">Lu, revient le {day(one["due"])}</button>')
    first = (today + timedelta(days=1)).isoformat()
    return form(f'<button class="btn" type="submit">Plus tard, le</button><input type="date" name="until" required min="{first}" value="{first}" aria-label="Le jour où elle revient">')


def framed(title: str, person, main: str, page: str, side: str, style: str) -> str:
    if not side:
        return shell(title, person, main, page, narrow=True, style=STYLE + style)
    return shell(title, person, f'<div class="task"><div>{main}</div><aside aria-label="Réglages de la tâche">{side}</aside></div>', page, style=STYLE + style)


def closing(one: dict, action: str) -> str:
    """À deux, la personne seule dit que c'est fini."""
    return f'<button class="btn" type="submit" formaction="{action}/fini">C\'est fait</button>' if one["partner"] else ""


def gesture_left(one: dict) -> tuple[str, str, str] | None:
    """(geste, titre, bouton) de ce que la personne peut encore écrire dans un fil qui n'attend pas sa réponse ;
    None si elle n'a rien à y écrire."""
    if one["kind"] == "demande" and one["status"] == "ouverte" and one["assignee"] != PERSON:
        return "message", f"Écrire à {actor(one['assignee'])} sur cette tâche", "Envoyer"
    if all(reader["actor"] != PERSON for reader in one["readers"]):
        return None
    if one["status"] == "ouverte" or (one["kind"] == "info" and (one["to"] or {}).get("actor") == PERSON):
        return "message", "Répondre", "Envoyer"
    if one["kind"] == "info":
        return None
    closing = [said_["author"] for said_ in one["messages"] if said_["kind"] in ("faite", "abandonnee")]
    if one["assignee"] == PERSON:
        # Retirée par la session, elle n'attend plus de réponse.
        return ("rouvrir", "Changer ta réponse", "Envoyer la nouvelle réponse") if closing[-1:] == [PERSON] else None
    return ("rouvrir", "Rouvrir la demande", "Rouvrir") if one["author"] == PERSON else None


def field(person, action: str, seen: str, draft: str, label: str, buttons: str) -> str:
    """Le texte libre : la réponse clôt la demande, une précision la laisse ouverte."""
    return (f'<form method="post" action="{action}/reponse" style="display: flex; flex-direction: column; gap: 10px; margin: 0">{seen}'
            f'<label class="label" for="texte">{label}</label>'
            f'<textarea class="field" id="texte" name="text" rows="5" style="font-size: 15px">\n{esc(draft)}</textarea>'
            f'<div class="actions">{buttons}<span class="small muted">Signé {esc(person.name)} (page).</span></div></form>')


def done(code: str) -> str:
    return note("good", {"reponse": "Réponse envoyée.", "message": "Message envoyé.", "close": "Fermé.", "fini": "Close.", "rouvrir": "Envoyé.",
                         "lu": "Marqué lu.", "quand": "Enregistré.", "etape": "Étape ajoutée.", "relancee": "Agent relancé sur cette tâche.", "passer": "Passée : son nouveau porteur l'a en « maintenant »."}.get(code, "Fait.")) if code else ""
