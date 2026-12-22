"""Le rendu HTML des demandes (celles d'un rôle, celles auxquelles la personne tient, ce qui s'est clos) : mêmes règles que ui.py,
tout est échappé, aucun script ; noms, signes et couleurs : lexique du README."""
import datetime
import urllib.parse

from . import agenda
from .rules import PERSON
from .ui import actor, age, ago, crumbs, esc, group_label, history_link, lasting, number, project_link, role_link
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


def stalled_said(since: int | None) -> str:
    return "" if since is None else f'<b class="stalled">à l\'arrêt depuis {lasting(since)}</b>'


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


def line(one: dict, *said: str, right: str = "", under: str = "", stalled: int | None = None) -> str:
    """Une demande : son urgence en couleur, son sujet, qui s'ouvre, puis ce qui la situe ; `stalled` : depuis
    quand elle est à l'arrêt."""
    situated = " · ".join(filter(None, (number(one), stalled_said(stalled), esc(" · ".join(filter(None, said))))))
    more = f'<span class="small">{esc(under)}</span>' if under else ""
    return (f'<li class="line demand {heat(one) if one["status"] == "ouverte" else ""}"><span style="display: flex; flex-direction: column; min-width: 0; flex: 1">'
            f'<a href="{demand_link(one)}">{esc(one["subject"])}</a>{more}'
            f'<span class="small muted">{situated}</span></span>'
            f'<span class="small muted" style="text-align: right; flex: none; max-width: 45%">{right or marks(one)}</span>{star_button(one)}</li>')


def came_from(one: dict) -> str:
    return "" if one["author"] == one["assignee"] else f"de {actor(one['author'])}"


def queued(one: dict, *said: str, stalled: int | None = None) -> str:
    return line(one, *said, came_from(one), f"ouverte {age(one['at'])}", stalled=stalled)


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


def of_role(name: str, found: dict, closed: list[dict], stalled: int | None = None) -> str:
    """Les vues d'un rôle, comme il les a sous les yeux, et ce qu'il a clos en dernier ; `stalled` : depuis
    quand sa demande en cours est à l'arrêt."""
    return ((view("Nouvelles", [line(one, f"de {actor(one['author'])}", age(one["last"]["at"])) for one in found["news"]])
             if found["news"] else "")
            + view("Maintenant", [queued(one, "en cours" if rank == 0 else "", stalled=None if rank else stalled) for rank, one in enumerate(found["now"])])
            + view("Plus tard", [queued(one) for one in found["later"]])
            + view("J'attends", [waited(one) for one in found["waiting"]])
            + (view("Dernières clôtures", [closed_line(one) for one in closed])
               + f'<p class="small" style="margin: 0"><a href="{esc(history_link(role=name))}">Tout l\'historique ›</a></p>' if closed else ""))


PLACES = {"now": "maintenant", "later": "plus tard"}


def placed(one: dict) -> str:
    if one["queue"] == "later" and one["returnsOn"]:
        return "datée"
    return PLACES.get(one["queue"], f"attend {one['owner']}" if one["owner"] else "pas encore rangée")


def of_person(rows: list[dict], roles: dict[str, dict]) -> str:
    """Tout ce à quoi la personne tient, dans tous les projets, et qui l'a noté si ce n'est pas elle
    (`starredBy`). `roles` : les rôles de l'équipe, par leur nom."""
    def shown(one: dict) -> str:
        role = roles.get(one["assignee"], {})
        is_current = (role.get("now") or {}).get("id") == one["id"]
        by = "" if one["starredBy"] == PERSON else f"étoile posée par {actor(one['starredBy'])}"
        return queued(one, one["assignee"], "en cours" if is_current else placed(one), by,
                      stalled=role.get("stalledSince") if is_current else None)
    return view("Tes priorités", [shown(one) for one in rows]) if rows else ""


def facts(one: dict) -> str:
    """Où en est une demande, sous son sujet : son porteur, sa file, ce qui presse, son lien."""
    if one["kind"] != "demande" or one["assignee"] == PERSON:
        return ref_said(one)
    said = [f"chez {esc(one['owner'] or actor(one['assignee']))}"]
    if one["status"] == "ouverte" and not one["owner"]:
        said.append(placed(one))
    return " · ".join(filter(None, (*said, marks(one))))


def home(one: dict, group: str | None) -> str:
    """D'où l'on vient à une demande qui n'est pas dans la boîte de la personne."""
    role = one["assignee"] if one["assignee"] not in (None, PERSON) else one["author"]
    return crumbs(("Équipe", "/equipe"), *(((group_label(group), project_link(group)),) if group else ()),
                  *(((role, role_link(role)),) if role and role != PERSON else ()), ("Demande" if one["kind"] == "demande" else "Info", None))
