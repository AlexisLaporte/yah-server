"""Le rendu des groupes à plusieurs personnes (groups_page.py) : ses groupes et leurs membres, et un groupe vu par une personne invitée.

Un humain est un rond plein, un agent un carré vide suivi du mot « agent » : la forme et le mot, jamais la couleur seule."""
import urllib.parse

from . import settings
from .members import OBSERVER, WORKER
from .rules import PERSON
from .ui import CSS, bar, esc, guest_bar, tinted
from .ui_invite import GRANTS
from .ui_invite import STYLE as INVITED
from .ui_manage import GROUP, one_line, views
from .ui_prose import prose, untitled

HOME = "/groupes"
# Au-delà, les messages plus anciens d'une tâche sont repliés.
SAID_SHOWN = 3
CLOSED = {"faite": ("dn", "fait"), "abandonnee": ("", "abandonné")}
STYLE = """
body { font-size: 15px; } 
main.narrow { gap: 26px; } section > h2 { margin: 0; font-size: 17px; } .crumbs a { display: inline-block; padding: 10px 0; } .crumbs + h1 { margin-top: -20px; }
.field { font-size: 16px; min-height: 44px; } .btn { min-height: 44px; } form.stack { display: grid; gap: 10px; }
.who { display: inline-flex; align-items: center; gap: 6px; color: var(--ink); max-width: 100%; } .who b { font-weight: 500; overflow-wrap: anywhere; } .who em { font-style: normal; color: var(--mute); }
.who i { flex: none; width: 24px; height: 24px; display: grid; place-items: center; font: 700 11px/1 var(--font); }
.who.human i { border-radius: 50%; background: var(--primary); color: var(--on); } .who.agent i { border-radius: 6px; border: 1.5px solid currentColor; }
.task { border-bottom: 1px solid var(--hair); } .task > summary { display: block; padding: 12px 0; } .task > summary > b { display: block; font-size: 15.5px; line-height: 1.35; overflow-wrap: anywhere; }
.task > summary:hover > b { text-decoration: underline; } .facts { display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: center; margin-top: 6px; font-size: 13px; color: var(--mute); }
.inside { display: grid; gap: 14px; padding: 2px 0 20px; } .inside p { margin: 0; } .said p { margin: 4px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.box { background: var(--card); border-radius: 14px; padding: 4px 16px; } .box > summary { font-weight: 600; } .box form { padding: 4px 0 14px; }
.member { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 16px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--hair); } .member form { padding: 0 0 8px; }
.group { display: block; border: 1px solid var(--bd); border-radius: 14px; padding: 14px 16px; margin-top: 10px; } .group b { font-size: 17px; } .dn { color: var(--good); font-weight: 600; }
.turn { font-weight: 600; } .older > summary { min-height: 40px; color: var(--mute); font-size: 13px; }
""" + INVITED


def link_to(account: int, group: str) -> str:
    return f"{HOME}/chez?{urllib.parse.urlencode({'c': account, 'g': group})}"


def link_of(account: int, member) -> str:
    """La page de ce qu'il voit : un groupe, ou une seule tâche."""
    return link_to(account, member.group) if member.task is None else f"{HOME}/tache?{urllib.parse.urlencode({'c': account, 'n': member.task})}"


def frame(me, title: str, body: str, has_space: bool = True) -> str:
    """`has_space` : faux pour une personne qui n'a pas d'espace à elle ; les pages du menu lui répondraient par un refus."""
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>{esc(title)} · yah</title><meta name="theme-color" content="#101011"><style>{CSS}{GROUP}{STYLE}</style></head><body>
{bar("equipe", me.name) if has_space else guest_bar(me.name)}
<main class="narrow">{body}</main></body></html>"""


def form(action: str, fields: dict, inside: str) -> str:
    hidden = "".join(f'<input type="hidden" name="{name}" value="{esc(str(value))}">' for name, value in fields.items())
    return f'<form class="stack" method="post" action="{HOME}/{action}">{hidden}{inside}</form>'


def button(gesture: str, said: str, kind: str = "") -> str:
    return f'<button class="btn {kind}" name="gesture" value="{gesture}" type="submit">{said}</button>'


def choices(name: str, label: str, values: list[tuple[str, str]], wanted: str = "") -> str:
    options = "".join(f'<option value="{esc(value)}"{" selected" if value == wanted else ""}>{esc(said)}</option>' for value, said in values)
    return f'<label class="small">{label}<select class="field" name="{name}">{options}</select></label>'


def folded(title: str, inside: str, is_open: bool = False) -> str:
    return f'<details class="box"{" open" if is_open else ""}><summary>{title}<span aria-hidden="true">+</span></summary>{inside}</details>'


def who(name: str, is_agent: bool = False) -> str:
    return (f'<span class="who {"agent" if is_agent else "human"}"><i aria-hidden="true">{esc(name[:2].upper())}</i><b>{esc(name)}</b>'
            f'{" <em>agent</em>" if is_agent and name != "un agent" else ""}</span>')


# ---------- Ses groupes ----------

PLACES = [(WORKER, "Intervenant : lit, écrit, reçoit des tâches"), (OBSERVER, "Observateur : lit, sans rien écrire")]


def home(me, people: list[dict], groups: list[str], mine: list, there: list, alone: list, said: str, has_space: bool = True, chosen: str = "") -> str:
    """`alone` : les tâches ouvertes à elle seule, avec la personne chez qui elles sont. `chosen` : le compte de la personne à faire entrer, déjà choisie (page « Entre vous »)."""
    if alone:
        said += (f"<section><h2>{'Une tâche ouverte pour toi' if len(alone) == 1 else 'Des tâches ouvertes pour toi'}</h2>"
                 + "".join(f'<a class="group" href="{esc(link_of(one["id"], member))}"><b>{esc(task["title"])}</b><br><span class="muted">chez {esc(one["name"])}{", à toi de jouer" if is_awaited(task) else ""}</span></a>'
                           for one, member, task in alone) + "</section>")
    entered = "".join(f'<a class="group" href="{esc(link_to(one["id"], group))}"><b>{esc(group)}</b><br><span class="muted">chez {esc(one["name"])}</span></a>' for one, group in there)
    names = sorted({one.group for one in mine})
    inside = "".join(f'<section><h2>{esc(name)}</h2>{"".join(member_line(one) for one in mine if one.group == name)}</section>' for name in names)
    if people and groups:
        adding = folded("Faire entrer une personne", form("membres", {}, choices("account", "Qui", [(str(one["id"]), one["name"]) for one in people], chosen)
                        + choices("group", "Dans quel groupe", [(one, one) for one in groups])
                        + (choices("place", "À quelle place", PLACES) if settings.has_places() else "")
                        + f'<p class="small" style="margin: 0"><b>Ce que cette personne verra</b></p>{GRANTS}'
                          '<p class="small" style="margin: 0">Les agents du groupe lui confieront des tâches sans que tu les relises'
                          f'{", sauf si elle observe : elle lit alors la même chose, sans écrire ni recevoir de tâche" if settings.has_places() else ""}.</p>'
                        + f'<div class="actions">{button("ajouter", "Faire entrer", "primary")}</div>'), is_open=not mine or bool(chosen))
    elif there and not groups:
        adding = ""
    elif people and alone and not entered:
        return frame(me, "Groupes", f"<h1>Groupes</h1>{said}", has_space)
    elif people:
        return frame(me, "Groupes", f"<h1>Groupes</h1>{said}{awaited([one['name'] for one in people])}", has_space)
    elif not has_space:
        return frame(me, "Groupes", f'<h1>Groupes</h1>{said}<p style="margin: 0">Tu n\'es dans aucun groupe. Pour entrer dans l\'un d\'eux, demande une invitation à la personne qui le tient.</p>', has_space)
    else:
        adding = '<p class="muted" style="margin: 0">Pour faire entrer quelqu\'un, lie-toi d\'abord à cette personne : <a href="/personnes"><b>Entre vous</b></a>.</p>'
    return frame(me, "Groupes", f"""<h1>Groupes</h1>{said}
{f"<section><h2>Où l'on t'a fait entrer</h2>{entered}</section>" if entered else ""}
{inside or ("" if entered else '<p class="muted" style="margin: 0">Aucune autre personne dans tes groupes pour l’instant.</p>')}{adding}""", has_space)


def awaited(names: list[str]) -> str:
    """Liée à quelqu'un, dans aucun groupe : le geste suivant est chez l'autre personne (dans l'application, Awaited.tsx)."""
    who = " ou ".join(filter(None, (", ".join(names[:-1]), names[-1])))
    return (f'<div class="group" style="overflow-wrap: anywhere"><b>{"Tes liens sont faits" if len(names) > 1 else f"Tu as bien rejoint {esc(who)}"}</b>'
            f'<p style="margin: 6px 0 0">Il reste une étape, et elle n\'est pas pour toi : {esc(who)} doit te faire entrer dans un groupe, depuis sa page « Groupes ».</p>'
            f'<p class="muted" style="margin: 6px 0 0">Tu n\'as rien à faire. Le groupe s\'affichera sur « <a href="/equipe"><u>Groupes</u></a> ».</p></div>')


def member_line(one) -> str:
    leaving = form("membres", {"account": one.account, "group": one.group},
                   f'<p class="small" style="margin: 0">{esc(one.name)} ne verra plus rien de ce groupe. Ses tâches ouvertes reviennent à qui les avait demandées.</p>'
                   f'<div class="actions">{button("retirer", "Retirer son accès", "danger")}</div>')
    if not settings.has_places():
        return f'<div class="member">{who(one.name)}<details><summary class="small muted">Retirer…</summary>{leaving}</details></div>'
    other, said = ((OBSERVER, "lira la même chose, sans plus rien écrire. Ses tâches ouvertes reviennent à qui les avait demandées.") if one.is_worker else
                   (WORKER, "pourra écrire et demander, et les agents du groupe lui confieront des tâches, sans rien lire de plus."))
    moving = form("membres", {"account": one.account, "group": one.group, "place": other},
                  f'<p class="small" style="margin: 0">{esc(one.name)} {said}</p><div class="actions">{button("ajouter", f"En faire un {other}")}</div>')
    return (f'<div class="member">{who(one.name)}<span class="small muted">{one.place}</span>'
            f'<details><summary class="small muted">Changer ou retirer…</summary>{moving}{leaving}</details></div>')


# ---------- Un groupe, pour une personne invitée ----------

def group(me, link: dict, member, tasks: list[dict], carriers: list[str], texts: dict[str, str], said: str, draft: dict, color: str | None, has_space: bool = True) -> str:
    where, owner = {"c": link["id"], "g": member.group}, link["name"]
    is_asking = "title" in draft
    asking = folded("Demander quelque chose", form("demander", where,
                    f'<label class="small">Quoi, en une ligne<input class="field" name="title" maxlength="120" required value="{esc(draft.get("title", ""))}"></label>'
                    f'<label class="small">Le détail, si besoin<textarea class="field" name="text" rows="3">{esc(draft.get("text", "") if is_asking else "")}</textarea></label>'
                    + choices("to", "À qui", [("", owner), *((one, f"{one}, agent") for one in carriers)], draft.get("to", "") if is_asking else "")
                    + f'<p class="small muted" style="margin: 0">Ce que tu demandes à un agent passe d\'abord par {esc(owner)}, qui le lui confie ou non.</p>'
                    + '<div class="actions"><button class="btn primary" type="submit">Demander</button></div>'), is_open=is_asking)
    is_open = [one for one in tasks if one["status"] == "ouverte"]
    mine = [one for one in is_open if one["isMine"]]
    shared = [one for one in is_open if one["isShared"] and not one["isMine"]]
    parts = [("À deux, un agent y travaille", shared),
             ("Tes demandes", [one for one in is_open if one["isAsked"] and not one["isMine"] and one not in shared]),
             ("Le groupe", [one for one in is_open if not one["isMine"] and not one["isAsked"] and one not in shared]),
             ("Terminées", [one for one in tasks if one["status"] != "ouverte"])]

    def block(title: str, rows: list[dict]) -> str:
        return f'<section><h2>{title} ({len(rows)})</h2>{"".join(item(one, where, owner, draft, len(mine) == 1 and one is mine[0], member.is_worker) for one in rows)}</section>' if rows else ""
    crew = [(owner, False, None), *([(me.name, False, len(mine))] if member.is_worker else []), *((name, True, sum(1 for one in is_open if one["isAgent"] and one["carrier"] == name)) for name in carriers)]
    first = block("À toi", mine) or '<section><h2>À toi</h2><p class="muted" style="margin: 6px 0 0">Rien ne t\'attend dans ce groupe.</p></section>'
    written = "".join(f'<section><h2>{title}</h2>{prose(untitled(texts[kind]))}</section>' for kind, title in (("brief", "But et règles donnés aux agents"), ("chantier", "Où en est le groupe")) if kind in texts)
    doing = one_line(texts.get("chantier") or "")
    if not member.is_worker:
        first, asking = '<p class="muted" style="margin: 0">Tu observes ce groupe : tu le lis, sans y écrire ni y recevoir de tâche.</p>', ""
    bodies = {"taches": first + asking + "".join(block(*part) for part in parts), "equipe": f'<section>{"".join(crew_line(*one) for one in crew)}</section>',
              "but": written or '<p class="muted" style="margin: 0">Rien n\'est encore écrit.</p>'}
    return frame(me, member.group, f'{f"<nav class=\"crumbs\" aria-label=\"Fil d'Ariane\"><a href=\"{HOME}\">‹ Groupes</a></nav>" if has_space else ""}<h1{tinted(color)}>{esc(member.group)}</h1><p class="lead" style="margin-top: -20px">Chez {esc(owner)}</p>'
                 f'{f"<p style=\"margin: -16px 0 0\"><b>En ce moment :</b> {esc(doing)}</p>" if doing else ""}{said}{views("taches", bodies)}', has_space)


def is_awaited(task: dict) -> bool:
    return task["isMine"] and task["status"] == "ouverte"


def single(me, link: dict, member, task: dict, said: str, draft: dict, has_space: bool = True) -> str:
    """Une seule tâche, pour une personne qui n'est pas du groupe."""
    owner = link["name"]
    return frame(me, task["title"], f"""{f'<nav class="crumbs" aria-label="Fil d’Ariane"><a href="{HOME}">‹ Groupes</a></nav>' if has_space else ""}<h1>Une tâche de {esc(owner)}</h1>
<p class="muted" style="margin: 0">{esc(owner)} t'a ouvert cette tâche, et elle seule. Tu lis la demande et ce qui s'y écrit depuis ; ce que tu y écris se lit de {esc(owner)}, de ses agents et des personnes qui la suivent.</p>{said}
{item(task, {"c": link["id"], "n": member.task}, owner, draft, True, True)}""", has_space)


def crew_line(name: str, is_agent: bool, count: int | None) -> str:
    """Quelqu'un du groupe ; `count` : ses tâches ouvertes, ou rien si elles ne se disent pas ici."""
    tasks = "" if count is None else f'<span class="small muted">{count or "aucune"} tâche{"s" if count > 1 else ""} ouverte{"s" if count > 1 else ""}</span>'
    return f'<div class="member">{who(name, is_agent)}{tasks}</div>'


def pair(one: dict, name: str, is_agent: bool) -> str:
    """Une tâche à deux : qui avec toi, et à qui de jouer."""
    turn = '<span class="turn st-wait">à toi de jouer</span>' if one["isMine"] else f'<span class="turn">au tour de {esc(name)}</span>'
    return f'<span class="who">{who("Toi")}<span class="muted">et</span>{who(name, is_agent)}</span>{turn}'


def item(one: dict, where: dict, owner: str, draft: dict, is_alone: bool, can_write: bool) -> str:
    def called(name: str) -> str:
        return owner if name == PERSON else name
    tone, state = CLOSED.get(one["status"], ("", "plus tard" if one["column"] == "later" else ""))
    is_urgent = one["priority"] == "P1" and one["status"] == "ouverte"
    facts = "".join(filter(None, (
        pair(one, called(one["partner"] if one["isMine"] else one["carrier"]), one["partner"] != PERSON if one["isMine"] else one["isAgent"]) if one["isShared"] and one["status"] == "ouverte" else not one["isMine"] and who(called(one["carrier"]), one["isAgent"]), state and f'<span class="{tone}">{state}</span>', is_urgent and '<b class="st-fail">urgent</b>',
        one["due"] and one["status"] == "ouverte" and f"<span>pour le {one['due']:%d/%m/%Y}</span>")))
    def speech(*pairs: tuple[str, str | None]) -> str:
        return "".join(f'<div class="said"><span class="small muted">{esc(label)}</span><p>{esc(body)}</p></div>' for label, body in pairs if body)
    talk = [(called(each["author"]), each["text"]) for each in one["messages"] if each["text"]]
    older = talk[:-SAID_SHOWN]
    said = (speech((f"Demandé par {called(one['author'])}", one["text"]))
            + (f'<details class="older"><summary>{len(older)} message{"s" if len(older) > 1 else ""} plus ancien{"s" if len(older) > 1 else ""} ›</summary>{speech(*older)}</details>' if older else "")
            + speech(*talk[-SAID_SHOWN:], ("Résultat", one["result"])))
    if one["isTyped"]:
        said = f'<p class="muted">{esc(owner)} l\'a écrite à un agent : tu n\'en vois que l\'état et qui la porte.</p>'
    elif one["isElsewhere"]:
        said = f'<p class="muted">Elle vient d\'un {"rôle privé" if one["isPrivate"] else "autre groupe"} : tu n\'en vois que l\'état et qui la porte.</p>'
    elif one["isBefore"]:
        said = f'<p class="muted">Écrite avant ton arrivée{", tu n\'en lis que la suite" if said else " : tu n\'en vois pas le texte"}.</p>{said}'
    elif not said:
        said = '<p class="muted">Rien d\'autre que son titre.</p>'
    is_draft = "title" not in draft and draft.get("id") == str(one["id"])
    return (f'<details class="task"{" open" if is_alone or is_draft else ""}><summary><b>{esc(f"Une demande de {owner}" if one["isTyped"] else one["title"])}</b>{f'<span class="facts">{facts}</span>' if facts else ''}</summary><div class="inside">'
            f'{said}'
            f'{gestures(one, where, draft.get("text", "") if is_draft else "") if can_write else ""}<p class="small muted">Tâche n° {one["id"]}</p></div></details>')


def gestures(one: dict, where: dict, text: str) -> str:
    if one["status"] != "ouverte":
        return ""

    def answering(label: str, *buttons: str) -> str:
        return form("geste", {**where, "id": one["id"], "version": one["version"]},
                    f'<label class="small">{label}<textarea class="field" name="text" rows="2">{esc(text)}</textarea></label><div class="actions">{"".join(buttons)}</div>')
    if one["isShared"]:
        said = f"Ta réponse à {esc(one['partner'])}, qui la reprend, ou ce qui est fait" if one["isMine"] else "Un mot, ou ce qui est fait"
        offered = "".join(form("geste", {**where, "id": one["id"], "version": one["version"], "text": option}, button("ecrire", esc(option), "" if rank else "primary"))
                          for rank, option in enumerate(one["options"]))
        return offered + answering(said, button("ecrire", "Répondre", "" if offered else "primary"), button("faite", "C'est fait"), button("abandonnee", "Abandonner"))
    if one["isMine"]:
        return answering("Ta réponse, ou ce qui est fait", button("faite", "C'est fait", "primary"), button("ecrire", "Répondre"), button("abandonnee", "Refuser"))
    if one["isAlone"]:
        return answering("Un mot dans cette tâche", button("ecrire", "Écrire", "primary"))
    if one["isAsked"]:
        can_write = one["carrier"] == PERSON
        return answering("Un mot, si besoin", *([button("ecrire", "Ajouter un mot")] if can_write else []), button("abandonnee", "Retirer ma demande"))
    return ""
