"""Le rendu HTML des demandes (celles d'un rôle, celles auxquelles la personne tient, ce qui s'est clos) : mêmes règles que ui.py,
tout est échappé, aucun script ; noms, signes et couleurs : docs/lexique.md."""
import datetime
import urllib.parse

from . import agenda, progress
from .rules import PERSON
from .team import role_state
from .ui import actor, age, ago, crumbs, esc, group_label, history_link, lasting, number, project_link, role_link
from .threads import current, is_unopened
from .ui_boite import STATUS_LABELS

EXCERPT = 160


def excerpt(body: str, limit: int) -> str:
    """Le début d'un texte, sans son titre : la page le nomme déjà."""
    text = body.split("\n", 1)[-1].strip() if body.startswith("# ") and "\n" in body else body
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def demand_link(one: dict) -> str:
    """Ce que la personne porte s'ouvre dans sa boîte ; le reste, à lire."""
    return f"/boite/{one['id']}" if one["assignee"] == PERSON else f"/demande/{one['id']}"


def days_left(one: dict) -> int | None:
    return None if one["due"] is None else (datetime.date.fromisoformat(one["due"]) - agenda.today()).days


def short(day: str) -> str:
    return f"{day[8:10]}/{day[5:7]}"


def due_said(one: dict) -> str:
    left = days_left(one)
    if left is None:
        return ""
    said = "en retard" if left < 0 else "aujourd'hui" if left == 0 else "demain" if left == 1 else ""
    if not said:
        return f"pour le {short(one['due'])}"
    return f'<b class="{"st-fail" if left <= 0 else ""}">{short(one["due"])}, {esc(said)}</b>'


def returns_said(one: dict) -> str:
    """Quand elle revient d'elle-même : son rappel, sinon le jour tiré de son échéance."""
    if not one["returnsOn"]:
        return ""
    return f"rappel {short(one['returnsOn'])}" if one["reminders"] else f"revient le {short(one['returnsOn'])}"


def heat(one: dict) -> str:
    """La couleur de son urgence (yah/agenda.py) : « fail » (rouge), « wait » (orange), ou rien."""
    return {"high": "fail", "medium": "wait"}.get(one["urgency"], "")


def rest_said(role: dict) -> str:
    """Pourquoi sa demande en cours n'avance pas : sa session au repos ou fermée, et depuis quand ; qui il attend.
    Un constat, pas une alerte : la personne n'a rien à y faire. Vide s'il travaille ou si c'est elle qu'il attend."""
    if role["now"] is None or role_state(role) in ("working", "waiting"):
        return ""
    names = role["waitsOn"]
    more = f" et {len(names) - 2} autre{'s' if len(names) > 3 else ''}" if len(names) > 2 else ""
    return esc(" · ".join(filter(None, (
        f"{'au repos' if role['open'] else 'session fermée'} depuis {lasting(role['stalledSince'])}" if role["stalledSince"] else "",
        f"attend {', '.join(names[:2])}{more}" if names else ""))))


def rests(roles: list[dict]) -> dict[int, str]:
    """La même chose, par demande en cours de ces rôles."""
    return {one["now"]["id"]: said for one in roles if (said := rest_said(one))}


def star_button(one: dict, is_named: bool = False) -> str:
    """L'étoile de la personne, sur toute demande ouverte qu'un rôle porte ; close, elle dit qu'elle y tenait.
    `is_named` : le bouton dit son geste en toutes lettres."""
    if one["status"] != "ouverte" or one["assignee"] == PERSON:
        return '<span title="tu y tenais">★</span>' if one["starred"] and not is_named else ""
    on = one["starred"]
    said = "Retirer l'étoile" if on else "J'y tiens : la faire passer devant"
    return (f'<form method="post" action="/demande/{one["id"]}/etoile" style="margin: 0"><input type="hidden" name="on" value="{"0" if on else "1"}">'
            + (f'<button class="btn" type="submit">{"★" if on else "☆"}&nbsp; {esc(said)}</button></form>' if is_named else
            f'<button class="star{" on" if on else ""}" type="submit" title="{esc(said)}" aria-label="{esc(said)}">{"★" if on else "☆"}</button></form>'))


def ref_said(one: dict) -> str:
    if not one["ref"]:
        return ""
    host = urllib.parse.urlsplit(one["ref"]).hostname or ""
    return f'<a href="{esc(one["ref"])}" target="_blank" rel="noopener">{"GitHub" if host == "github.com" else "Lien"} ›</a>'


def marks(one: dict) -> str:
    """Ce qui presse et où en lire plus : bloquante, priorité, retour, échéance, lien."""
    if one["status"] != "ouverte":
        return ref_said(one)
    blocked = '<b class="st-fail">bloquante</b>' if one["blocking"] else ""
    colour = {"fail": "st-fail", "wait": "st-wait"}.get(heat(one), "") if one["priority"] in ("P1", "P2") else ""
    rank = f'<b class="{colour}">{esc(one["priority"])}</b>' if one["priority"] else ""
    return " · ".join(filter(None, (blocked, rank, returns_said(one), due_said(one), ref_said(one))))


def step_said(one: dict) -> str:
    """Où en sont ses étapes, ou l'ensemble dont elle est une étape."""
    if whole := one["partOf"]:
        return f'étape de <a href="/demande/{whole["id"]}">{esc(whole["subject"])}</a>' + (f" · attend n° {str(one['startsAfter'])[-3:]}" if one["startsAfter"] else "")
    return esc(progress.count(one["steps"]))


def line(one: dict, *said: str, right: str = "", under: str = "", rest: str = "") -> str:
    """Une demande : son urgence en couleur, son sujet, qui s'ouvre, puis ce qui la situe ; `rest` : pourquoi elle
    n'avance pas (rest_said)."""
    situated = " · ".join(filter(None, (number(one), step_said(one), rest, esc(" · ".join(filter(None, said))))))
    more = f'<span class="small">{esc(under)}</span>' if under else ""
    return (f'<li class="line demand {heat(one) if one["status"] == "ouverte" else ""}"><span style="display: flex; flex-direction: column; min-width: 0; flex: 1">'
            f'<a href="{demand_link(one)}">{esc(one["subject"])}</a>{more}'
            f'<span class="small muted">{situated}</span></span>'
            f'<span class="small muted" style="text-align: right; flex: none; max-width: 45%">{right or marks(one)}</span>{star_button(one)}</li>')


def came_from(one: dict) -> str:
    return "" if one["author"] == one["assignee"] else f"de {actor(one['author'])}"


def queued(one: dict, *said: str, rest: str = "") -> str:
    return line(one, *said, came_from(one), f"ouverte {age(one['at'])}", rest=rest)


def waited(one: dict, *said: str) -> str:
    return line(one, *said, f"chez {one['owner'] or actor(one['assignee'])}", f"ouverte {age(one['at'])}")


def closed_line(one: dict, *said: str) -> str:
    return line(one, *said, came_from(one), f"{STATUS_LABELS[one['status']]} {ago(one['closedAt'])}",
                under=excerpt(one["result"] or "", EXCERPT))


def view(title: str, items: list[str], hint: str = "", is_folded: bool = False) -> str:
    count = f' <span class="muted">{len(items)}</span>' if items else ""
    inner = f'<ul class="items">{"".join(items) or "<li class=\"line muted\">Rien.</li>"}</ul>'
    note = f'<p class="small muted" style="margin: 0">{esc(hint)}</p>' if hint and items else ""
    if is_folded and items:
        return (f'{note}<details><summary><h2 class="label">{esc(title)}{count}</h2><span class="small muted">montrer ›</span></summary>'
                f'{inner}</details>')
    return f'<section><h2 class="label">{esc(title)}{count}</h2>{note}{inner}</section>'


def of_role(name: str, found: dict, closed: list[dict], rest: str = "") -> str:
    """Les vues d'un rôle, comme il les a sous les yeux, et ce qu'il a clos en dernier ; `rest` : pourquoi sa
    demande en cours n'avance pas."""
    doing = current(found["now"])
    return ((view("Nouvelles", [line(one, f"de {actor(one['author'])}", age(one["last"]["at"])) for one in found["news"]])
             if found["news"] else "")
            + view("Maintenant", [queued(one, "à lire" if is_unopened(one) else "en cours" if one is doing else "", rest=rest if one is doing else "")
                                  for one in found["now"]])
            + view("Plus tard", [queued(one) for one in found["later"]])
            + view("J'attends", [waited(one) for one in found["waiting"]])
            + (view("Dernières clôtures", [closed_line(one) for one in closed])
               + f'<p class="small" style="margin: 0"><a href="{esc(history_link(role=name))}">Tout l\'historique ›</a></p>' if closed else ""))


PLACES = {"now": "maintenant", "later": "plus tard"}


def placed(one: dict) -> str:
    if one["queue"] == "later" and one["returnsOn"]:
        return "datée"
    if one["owner"]:
        return f"attend {one['owner']}"
    return f"{PLACES[one['queue']]}, à lire" if is_unopened(one) else PLACES[one["queue"]]


def named(name: str | None) -> str:
    """Un acteur, avec le lien vers sa page si c'est un rôle."""
    return f"<b>{esc(actor(name))}</b>" if name in (None, PERSON) else f'<a href="{esc(role_link(name))}"><b>{esc(name)}</b></a>'


def facts(one: dict) -> str:
    """Où en est une demande, sous son sujet : qui la porte, qui l'a demandée, sa file, ce qui presse, son lien."""
    if one["kind"] != "demande" or one["assignee"] == PERSON:
        return ref_said(one)
    said = [f"portée par {named(one['assignee'])}"]
    if one["author"] != one["assignee"]:
        said.append(f"demandée par {named(one['author'])}")
    if one["status"] == "ouverte":
        said.append(esc(placed(one)))
        if one["waitingFor"]:
            said.append(esc(f"attend : {one['waitingFor']}"))
    return " · ".join(filter(None, (*said, marks(one))))


def home(one: dict, group: str | None) -> str:
    """D'où l'on vient à une demande qui n'est pas dans la boîte de la personne."""
    role = one["assignee"] if one["assignee"] not in (None, PERSON) else one["author"]
    return crumbs(("Équipe", "/equipe"), *(((group_label(group), project_link(group)),) if group else ()),
                  *(((role, role_link(role)),) if role and role != PERSON else ()), ("Demande" if one["kind"] == "demande" else "Info", None))
