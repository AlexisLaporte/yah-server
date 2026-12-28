"""Le rendu HTML de la boîte de la personne (routes/boite.py) : mêmes règles que ui.py, tout est
échappé, aucun script ; noms et signes : docs/lexique.md."""
from .rules import PERSON
from .threads import is_asked
from .ui import actor, ago, esc, moment, note, number, shell

STATUS_LABELS = {"ouverte": "ouverte", "faite": "faite", "abandonnee": "abandonnée"}
QUEUES = {"now": "maintenant", "later": "plus tard"}

__all__ = ["done", "first_asked", "index", "kind_of", "note", "sign_of", "thread_page"]


def kind_of(one: dict) -> str:
    if not is_asked(one):
        return "Nouvelle"
    return "Bloqué" if one["blocking"] else "Demande"


def sign_of(one: dict) -> str:
    """Ce qui attend une réponse ressort (safran, rouge), le reste est neutre."""
    if not is_asked(one):
        return "off"
    return "fail" if one["blocking"] else "wait"


def first_asked(waiting: list[dict]) -> list[dict]:
    """Les blocages, les autres demandes, puis les nouvelles."""
    return sorted(waiting, key=lambda one: (not is_asked(one), not one["blocking"]))


def item(one: dict) -> str:
    sign = sign_of(one)
    strong = " strong" if sign != "off" else ""
    label = f'<strong class="st-{sign}">{kind_of(one)}</strong>' if sign != "off" else kind_of(one)
    return (f'<li><a class="msg" href="/boite/{one["id"]}"><span class="dot {sign}" aria-hidden="true"></span>'
            f'<span><span class="subject{strong}">{esc(one["subject"])}</span>'
            f'<span class="meta">{number(one)} · {label} · {esc(one["author"] or "sans rôle")} · {esc(ago(one["last"]["at"]))}</span></span></a></li>')


def notifications(push_key: str | None) -> str:
    """Le réglage des notifications de cet appareil : static/push.js le montre et le fait marcher ;
    sans script, il reste caché."""
    return (f'<div id="push" data-key="{esc(push_key or "")}" hidden style="border-top: 1px solid var(--hair); padding: 10px 0">'
            f'<div style="display: flex; flex-direction: column; gap: 8px"><span>Notifications sur cet appareil</span>'
            f'<span id="push-state" class="small muted" role="status"></span><div class="actions">'
            f'<button class="btn primary" type="button" id="push-on" hidden>Activer sur cet appareil</button>'
            f'<button class="btn" type="button" id="push-test" hidden>Envoyer un essai</button>'
            f'<button class="btn" type="button" id="push-off" hidden>Couper sur cet appareil</button></div>'
            f'<span class="small muted">Les demandes qui t\'attendent, hors pause.</span></div></div>')


def index(person, waiting: list[dict], paused: dict | None, message: str = "", push_key: str | None = None) -> str:
    """`waiting` : les en-têtes de ce qui attend la personne."""
    banner = (f'<div class="note bad actions" style="justify-content: space-between"><span><strong>En pause</strong> '
              f'depuis {esc(moment(paused["since"]))} ({esc(paused["by"])}) : aucun message ne devient un tour.</span>'
              f'<form method="post" action="/boite/pause" style="margin: 0"><input type="hidden" name="action" value="off">'
              f'<button class="btn" type="submit">Reprendre la remise</button></form></div>') if paused else ""
    asked = sum(map(is_asked, waiting))
    news = len(waiting) - asked
    items = (f'<ul class="items">{"".join(map(item, first_asked(waiting)))}</ul>' if waiting
             else '<p class="muted">Rien ne t\'attend.</p>')
    seen = max((one["last"]["id"] for one in waiting), default=0)
    read_all = (f'<form method="post" action="/boite/lu" style="margin: 0"><input type="hidden" name="upTo" value="{seen}">'
                f'<button class="btn" type="submit">Marquer les nouvelles lues</button></form>') if news else ""
    pause = ('' if paused else
             '<details><summary><span>Pause</span><span class="small muted">remise normale ›</span></summary>'
             '<div style="padding-bottom: 12px" class="actions"><p class="small muted" style="margin: 0">En pause, aucun '
             'message ne devient un tour, et aucune notification ne part.</p>'
             '<form method="post" action="/boite/pause" style="margin: 0"><input type="hidden" name="action" value="on">'
             '<button class="btn" type="submit">Mettre en pause</button></form></div></details>')
    counts = [f"{n} {word}{'s' if n > 1 else ''}" for n, word in ((asked, "demande"), (news, "nouvelle")) if n]
    body = (f'<div><h1>Boîte</h1><p class="lead small">{" et ".join(counts) or "Rien ne t\'attend"} · '
            f'{"en pause" if paused else "remise normale"}</p></div>{banner}{message}'
            f'<section aria-label="Ce qui t\'attend">{items}{read_all}</section>'
            f'<section style="border-top: 1px solid var(--hair); padding-top: 8px"><h2 class="label">Réglages</h2>'
            f'{notifications(push_key)}{pause}</section>')
    return shell("yah · boîte", person, body, "boite", narrow=True)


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
        said.append(f"priorité {detail['priority'] or 'retirée'}")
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
            "rangee": arranged(detail), "faite": "close : faite",
            "abandonnee": "close : abandonnée", "rouverte": "rouverte"}[one["kind"]]


def said(one: dict, is_first: bool) -> str:
    """Un message du fil ; l'auteur et l'heure du premier sont dans l'en-tête de la page."""
    who = "yah" if one["author"] is None and one["channel"] in ("conversion", "rappel", "etapes") else actor(one["author"])
    meta = "" if is_first else (f'<p class="small muted" style="margin: 0 0 4px">'
                                f'{esc(" · ".join(filter(None, (who, gesture_of(one), ago(one["at"])))))}</p>')
    text = (f'<div style="white-space: pre-wrap; font-size: 15px; line-height: 1.6">{esc(one["text"])}</div>'
            if one["text"] else "")
    line = "" if is_first else ' style="border-top: 1px solid var(--hair); padding-top: 12px"'
    return f"<div{line}>{meta}{text}</div>"


def thread_page(person, one: dict, message: str = "", draft: str = "", trail: str = "", facts: str = "", star: str = "", when: str = "", style: str = "",
                session: str = "") -> str:
    """Un fil avec ses messages, et ce que la personne peut y faire : écrire, dans toute demande ouverte.
    `trail` : d'où l'on vient, sinon la boîte ; `facts` : où en est la demande, `star` : le bouton de
    son étoile (ui_demands), `when` : quand la faire (ui_tasks), et son `style` ;
    `session` : celle de son porteur, à ouvrir (ui_equipe)."""
    page = "equipe" if trail else "boite"
    asked, sign = is_asked(one), sign_of(one)
    state = "attend ta réponse" if asked else STATUS_LABELS.get(one["status"], "")
    label = " · ".join(filter(None, (kind_of(one) if asked or one["kind"] == "info" else "Demande", state)))
    chip = (f'<span class="chip {sign if asked else "idle"}"><span class="dot {sign}" aria-hidden="true"></span>{esc(label)}</span>')
    first, *rest = one["messages"]
    where = f' · {first["machine"]}' if first["machine"] else ""
    head = (f'{trail or "<nav class=\"crumbs\"><a href=\"/boite\">‹ Boîte</a></nav>"}'
            f'<div style="display: flex; flex-direction: column; gap: 8px; align-items: flex-start">{chip}'
            f'<h1>{esc(one["subject"])}</h1><p class="small muted" style="margin: 0">'
            f'{number(one)} · {esc(actor(one["author"]))}{esc(where)} · {esc(ago(one["at"]))}</p>'
            f'{f"<p class=\"small muted\" style=\"margin: 0\">{facts}</p>" if facts else ""}{session}{star}</div>{message}{when}'
            f'{said(first, True)}{"".join(said(m, False) for m in rest)}')
    action, seen = f"/boite/{one['id']}", f'<input type="hidden" name="upTo" value="{one["last"]["id"]}">'
    title = f"{one['subject']} · yah"
    unread = any(r["unread"] for r in one["readers"] if r["actor"] == PERSON)
    if not asked:
        read = (f'<form method="post" action="{action}/lu" style="margin: 0">{seen}'
                f'<button class="btn primary" type="submit">Marquer lu</button></form>') if unread else ""
        write = ""
        if (gesture := gesture_left(one)) is not None:
            path, label, button = gesture
            write = field(person, action, seen, draft, label,
                          f'<button class="btn" type="submit" formaction="{action}/{path}">{button}</button>')
        return shell(title, person, head + read + write, page, narrow=True, style=style)
    choices = "".join(
        f'<form method="post" action="{action}/reponse" style="margin: 0">{seen}<input type="hidden" name="choice" value="{rank}">'
        f'<button class="btn block{" primary" if rank == 0 else ""}" type="submit">{esc(option)}</button></form>'
        for rank, option in enumerate(one["options"] or []))
    body = (head + (f'<section style="display: flex; flex-direction: column; gap: 10px"><h2 class="label">Choisir</h2>'
                    f'{choices}</section>' if choices else "")
            + field(person, action, seen, draft, "Ou répondre librement" if choices else "Répondre",
                    f'<button class="btn{"" if choices else " primary"}" type="submit">Envoyer la réponse</button>'
                    f'<button class="btn" type="submit" formaction="{action}/message">Demander une précision</button>')
            + f'<details style="border-top: 1px solid var(--hair)"><summary><span class="small muted">Autres gestes ›</span></summary>'
            f'<form method="post" action="{action}/close" style="margin: 0 0 8px">{seen}'
            f'<button class="btn danger" type="submit">Fermer sans répondre</button></form></details>')
    return shell(title, person, body, "boite", narrow=True)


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
    return note("good", {"reponse": "Réponse envoyée.", "message": "Message envoyé.", "close": "Fermé.", "rouvrir": "Envoyé.",
                         "lu": "Marqué lu.", "quand": "Enregistré.", "etape": "Étape ajoutée.", "passer": "Passée : son nouveau porteur l'a en « maintenant ».", "pause": "Pause posée.", "reprise": "Remise reprise."}.get(code, "Fait.")) if code else ""
