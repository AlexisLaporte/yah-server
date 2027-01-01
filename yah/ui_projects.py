"""La page « Projets » (projects_page.py) : une même liste de tâches pour des personnes et leurs sessions, rangée par porteur ou par état."""
import datetime

from .commons.shared import Actor, carries, is_answered, signed, waits_for_hand, wrote
from .rules import key
from .ui import CSS, bar, esc

HOME = "/projets"
STATES = {"a_faire": ("À faire", ""), "en_cours": ("En cours", "run"), "en_attente": ("En attente", "wait"),
          "faite": ("Faite", "ok"), "refusee": ("Refusée", "fail"), "retiree": ("Retirée", "")}
STYLE = """
main { gap: 20px; } .add { display: flex; gap: 8px; flex-wrap: wrap; } .add > input { flex: 1 1 260px; min-width: 0; } .add .field { width: auto; min-height: 44px; }
.add details { flex: 1 1 100%; } .add details > * + * { margin-top: 8px; } .add textarea.field { width: 100%; }
.seg { display: inline-flex; align-self: flex-start; border: 1px solid var(--bd); border-radius: 8px; overflow: hidden; }
.seg label { padding: 9px 14px; font-size: 13px; cursor: pointer; } .seg input { position: absolute; opacity: 0; }
.seg label:has(:checked) { background: var(--primary); color: var(--on); } .seg label:has(:focus-visible) { outline: 2px solid var(--run); outline-offset: -4px; }
main:has(#par-etat:checked) .par-porteur, main:has(#par-porteur:checked) .par-etat { display: none; }
section > h2 { margin: 0 0 2px; font-size: 15px; } section > h2 span { font-weight: 400; color: var(--mute); }
.tag { border: 1px solid var(--bd); border-radius: 99px; padding: 0 8px; font-size: 12px; }
.tasks { list-style: none; margin: 0; padding: 0; } .tasks > li { display: grid; grid-template-columns: 32px 1fr; border-top: 1px solid var(--hair); }
.tick { margin: 0; } .tick button { width: 32px; height: 44px; padding: 0; border: 0; background: none; cursor: pointer; }
.tick button::before { content: ""; display: block; width: 18px; height: 18px; border: 1.5px solid var(--mute); border-radius: 5px; } .tick button:hover::before { background: var(--hair); }
.tasks summary { display: grid; grid-template-columns: 1fr auto; gap: 12px; padding: 12px 0; min-height: 44px; cursor: pointer; list-style: none; }
.tasks summary::-webkit-details-marker { display: none; } .tasks b { font-weight: 500; overflow-wrap: anywhere; } .tasks p { margin: 2px 0 0; }
.tasks .open { padding: 0 0 14px; } .tasks .open > * + * { margin-top: 10px; } .tasks .actions { flex-wrap: wrap; }
.late { color: var(--fail); } .dot.ok { background: var(--good); } .is-closed b { text-decoration: line-through; color: var(--mute); }
blockquote { margin: 0; padding: 2px 0 2px 12px; border-left: 3px solid var(--bd); white-space: pre-wrap; overflow-wrap: anywhere; }
.settings summary { font-weight: 600; padding: 12px 0; } .settings form { margin: 0 0 12px; } .settings label { display: block; padding: 6px 0; }
.nav { display: flex; }
"""


def frame(me, title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>{esc(title)} · yah</title><meta name="theme-color" content="#101011"><style>{CSS}{STYLE}</style></head><body>
{bar("equipe", me.name)}
<main class="narrow">{body}</main></body></html>"""


def first_page(me, note: str) -> str:
    return frame(me, "Groupes partagés", f"""<h1>Groupes partagés</h1>{note}<p>Un groupe partagé est une même liste de tâches, pour toi, les personnes à qui tu es lié et vos sessions.
Pour te lier à quelqu'un : <a href="/personnes">Entre vous</a>.</p>{creating()}""")


def creating() -> str:
    return (f'<form class="add" method="post" action="{HOME}/creer"><input class="field" name="name" maxlength="80" required aria-label="Nom du groupe" placeholder="Nom du nouveau groupe partagé">'
            '<button class="btn primary" type="submit">Créer</button></form>')


def page(me, mine: list[dict], project: dict, people: list[dict], tasks: list[dict], linked: list[dict], roles: list[str], note: str, draft: dict) -> str:
    names = {one["id"]: "toi" if one["id"] == me.account else one["name"] for one in people}
    people = sorted(people, key=lambda one: one["id"] != me.account)
    others = "".join(f'<a href="{HOME}?p={one["id"]}">{esc(one["name"])}</a>' for one in mine if one["id"] != project["id"])
    body = f"""<div><h1>{esc(project["name"])}</h1><p class="lead">{esc(told(people, names))}</p></div>{f'<nav class="nav" aria-label="Autres groupes partagés">{others}</nav>' if others else ""}{note}
{adding(me, project, people, names, draft)}
<div class="seg" role="radiogroup" aria-label="Ranger par"><label><input type="radio" name="par" id="par-porteur" checked>Par porteur</label><label><input type="radio" name="par" id="par-etat">Par état</label></div>
{lists(me, people, names, tasks)}
{settings(me, project, people, linked, roles)}"""
    return frame(me, project["name"], body)


def told(people: list[dict], names: dict[int, str]) -> str:
    sessions = [role if names[one["id"]] == "toi" else signed(role, one["id"], names) for one in people for role in one["roles"]]
    who = ", ".join(names[one["id"]] for one in people)
    return f"{who[:1].upper()}{who[1:]}" + (f" et {len(sessions)} session{'s' if len(sessions) > 1 else ''} : {', '.join(sessions)}" if sessions else "")


def adding(me, project: dict, people: list[dict], names: dict[int, str], draft: dict) -> str:
    wanted = draft.get("carrier", "")
    options = [(str(one["id"]), names[one["id"]].capitalize() if one["id"] in names and names[one["id"]] == "toi" else one["name"]) for one in people]
    options += [(f"{one['id']}/{role}", f"{role} (session{'' if one['id'] == me.account else f' de {one['name']}'})") for one in people for role in one["roles"]]
    choices = "".join(f'<option value="{esc(value)}"{" selected" if value == wanted else ""}>{esc(name)}</option>' for value, name in options)
    return f"""<form class="add" method="post" action="{HOME}/ajouter"><input type="hidden" name="project" value="{project["id"]}">
<input class="field" name="title" maxlength="120" required aria-label="Nouvelle tâche" placeholder="Ajouter une tâche au groupe" value="{esc(draft.get("title", ""))}">
<select class="field" name="carrier" aria-label="Porteur">{choices}</select><button class="btn primary" type="submit">Ajouter</button>
<details{" open" if draft.get("text") or draft.get("due") else ""}><summary class="small muted">Détail et échéance</summary><textarea class="field" name="text" rows="3" aria-label="Détail">
{esc(draft.get("text", ""))}</textarea><input class="field" type="date" name="due" aria-label="Échéance" value="{esc(draft.get("due", ""))}"></details></form>"""


def lists(me, people: list[dict], names: dict[int, str], tasks: list[dict]) -> str:
    live, closed = ([row for row in tasks if (row["closed_at"] is None) is is_open] for is_open in (True, False))

    def of(row):
        return row["carrier"], row["carrier_role"]
    keys = [(one["id"], None) for one in people] + [(one["id"], role) for one in people for role in one["roles"]]
    by_carrier = [("À toi" if one == (me.account, None) else one[1] if one[0] == me.account else signed(one[1], one[0], names), one[1] is not None, [row for row in live if of(row) == one]) for one in keys]
    by_state = [(STATES[state][0], False, [row for row in live if row["status"] == state]) for state in ("a_faire", "en_cours", "en_attente")]
    if not tasks:
        return '<p class="muted">Aucune tâche pour l\'instant.</p>'
    return "".join([
        *(section(title, is_session, rows, me, names, "par-porteur") for title, is_session, rows in by_carrier),
        *(section(title, False, rows, me, names, "par-etat", with_carrier=True) for title, _, rows in by_state),
        section("Terminées", False, closed, me, names, "", with_carrier=True)])


def section(title: str, is_session: bool, rows: list[dict], me, names: dict[int, str], kind: str, with_carrier: bool = False) -> str:
    if not rows:
        return ""
    items = "".join(f"<li{' class=\"is-closed\"' if row['closed_at'] else ''}>{tick(row, me)}{item(row, me, names, with_carrier)}</li>" for row in rows)
    return f'<section class="{kind}"><h2>{esc(title)} {"<span class=\"tag\">session</span> " if is_session else ""}<span>{len(rows)}</span></h2><ul class="tasks">{items}</ul></section>'


def item(row: dict, me, names: dict[int, str], with_carrier: bool) -> str:
    state, dot = STATES[row["status"]]
    def by(role: str | None, account: int) -> str:
        return role if role and account == me.account else signed(role, account, names)
    said = [state + (f" : {row['waits_for']}" if row["waits_for"] else ""), *([by(row["carrier_role"], row["carrier"])] if with_carrier else []), f"demandée par {by(row['author_role'], row['author'])}"]
    if waits_for_hand(row):
        said.insert(1, "pas encore confiée à la session")
    texts = "".join(f'<div><p class="small muted">{label}</p><blockquote>{esc(body)}</blockquote></div>' for label, body in (("Détail", row["text"]), ("Réponse", row["result"])) if body)
    return (f'<details><summary><div><b>{esc(row["title"])}</b><p class="small muted"><span class="dot {dot}"></span> {esc(" · ".join(said))}</p></div>{due(row)}</summary>'
            f'<div class="open">{texts}{gestures(row, me)}<p class="small muted">Tâche n° {row["id"]}</p></div></details>')


def tick(row: dict, me) -> str:
    """Terminer d'un geste, sans ouvrir la ligne."""
    can = row["closed_at"] is None and carries(Actor(me.account), row)
    inside = (f'<input type="hidden" name="id" value="{row["id"]}"><input type="hidden" name="project" value="{row["project_id"]}">'
              f'<button name="gesture" value="faite" type="submit" aria-label="Terminer : {esc(row["title"])}"></button>') if can else ""
    return f'<form class="tick" method="post" action="{HOME}/geste">{inside}</form>'


def due(row: dict) -> str:
    if row["due"] is None:
        return ""
    late = (datetime.date.today() - row["due"]).days if row["closed_at"] is None else 0
    return f'<span class="small late">en retard de {late} jour{"s" if late > 1 else ""}</span>' if late > 0 else f'<span class="small muted">{row["due"]:%d/%m/%Y}</span>'


def gestures(row: dict, me) -> str:
    actor, forms = Actor(me.account), []
    if row["closed_at"] is not None:
        return form(row, button("dire", f"Donner la réponse à « {esc(row['author_role'])} »")) if is_answered(row, me.account) else ""
    if row["carrier"] == me.account and waits_for_hand(row):
        forms.append(form(row, button("confier", f"Confier à « {esc(row['carrier_role'])} »", "primary")))
    if carries(actor, row):
        start = button("en_cours", "Commencer") if row["status"] != "en_cours" else button("a_faire", "Remettre à faire")
        forms.append(form(row, button("faite", "Faite", "primary") + start + button("en_attente", "En attente") + button("refusee", "Refuser"),
                          '<input class="field" name="said" aria-label="Un mot" placeholder="Le résultat, ou ce qu\'elle attend">'))
    if wrote(actor, row):
        forms.append(form(row, button("retiree", "Retirer la tâche")))
    return "".join(forms)


def form(row: dict, buttons: str, inside: str = "") -> str:
    return f'<form class="stack" method="post" action="{HOME}/geste"><input type="hidden" name="id" value="{row["id"]}"><input type="hidden" name="project" value="{row["project_id"]}">{inside}<div class="actions">{buttons}</div></form>'


def button(gesture: str, said: str, kind: str = "") -> str:
    return f'<button class="btn {kind}" name="gesture" value="{gesture}" type="submit">{said}</button>'


def settings(me, project: dict, people: list[dict], linked: list[dict], roles: list[str]) -> str:
    is_author, inside = project["author"] == me.account, {one["id"] for one in people}
    own = next((one["roles"] for one in people if one["id"] == me.account), [])

    def member(buttons: str, fields: str = "") -> str:
        return f'<form method="post" action="{HOME}/membres"><input type="hidden" name="project" value="{project["id"]}">{fields}<div class="actions">{buttons}</div></form>'
    parts = []
    if roles:
        boxes = "".join(f'<label><input type="checkbox" name="role" value="{esc(role)}"{" checked" if key(role) in own else ""}> {esc(role)}</label>' for role in roles)
        parts.append(f'<details><summary>Tes sessions dans le groupe ({len(own)})</summary><p class="small muted">Elles lisent toutes les tâches et en ajoutent à leur nom, sans que tu les relises. '
                     f'Une tâche écrite par quelqu\'un d\'autre pour une de tes sessions attend que tu la lui confies.</p>{member(button("roles", "Enregistrer"), boxes)}</details>')
    if is_author:
        free = [one for one in linked if one["id"] not in inside]
        adding_ = member(button("ajouter", "Ajouter"), f'<select class="field" name="account" aria-label="Personne">{"".join(f"<option value=\"{one['id']}\">{esc(one['name'])}</option>" for one in free)}</select>') if free else (
            '<p class="small muted">Pour ajouter quelqu\'un, lie-toi d\'abord à cette personne : <a href="/personnes">Entre vous</a>.</p>')
        leaving = "".join(member(button("retirer", f"Retirer {esc(one['name'])}"), f'<input type="hidden" name="account" value="{one["id"]}">') for one in people if one["id"] != me.account)
        parts.append(f"<details><summary>Personnes ({len(people)})</summary>{adding_}{leaving}</details>")
        parts.append(f'<details><summary>Fermer ce groupe partagé</summary><p class="small muted">Plus personne ne le voit.</p>{member(button("fermer", "Fermer ce groupe partagé", "danger"))}</details>')
    else:
        parts.append(f'<details><summary>Sortir de ce groupe partagé</summary><p class="small muted">Tes tâches ouvertes reviennent à la personne qui l\'a créé.</p>{member(button("sortir", "Sortir", "danger"))}</details>')
    parts.append(f"<details><summary>Créer un autre groupe partagé</summary>{creating()}</details>")
    return f'<section class="settings">{"".join(parts)}</section>'
