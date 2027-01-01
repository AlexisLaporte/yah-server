"""Le rendu HTML de l'historique (routes/history.py) : mêmes règles que ui.py, tout est échappé, aucun
script ; noms : docs/lexique.md."""
import re
import urllib.parse
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from . import settings
from .history import plain, words_of
from .rules import PERSON
from .ui import actor, esc, group_label, moment, number, shell, span
from .ui_boite import STATUS_LABELS, gesture_of
from .ui_demands import demand_link, excerpt

# Dans l'adresse : la famille de l'API, et son nom. « tout » les réunit.
FAMILIES = {"tout": (None, "Tout"), "roles": ("roles", "Entre agents"), "toi": ("person", "Avec toi"), "soi": ("self", "Tâches d'un agent")}
STATES = {"faite": "Faites", "abandonnee": "Abandonnées"}
RESULT, MESSAGE, AROUND = 220, 900, 90
WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")

STYLE = """
.filters { display: flex; flex-direction: column; gap: 12px; }
.filters form { display: flex; gap: 8px; flex-wrap: wrap; margin: 0; }
.filters .field { width: auto; min-height: 44px; }
.filters input[type=search] { flex: 1 1 280px; min-width: 0; border-radius: 999px; padding: 0 16px; font-size: 16px; }
.pills { display: flex; gap: 8px; flex-wrap: wrap; }
.pill { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; padding: 0 16px; border: 1px solid var(--bd); border-radius: 999px;
  color: var(--ink); font-weight: 600; white-space: nowrap; }
.pill:hover { text-decoration: none; background: var(--card); } .pill span { font-weight: 400; }
.pill[aria-current] { background: var(--primary); border-color: var(--primary); color: var(--on); }
.past { list-style: none; margin: 0; padding: 0; } .past > li { border-top: 1px solid var(--hair); } .past > li:first-child { border-top: 0; }
.past summary { justify-content: flex-start; align-items: baseline; gap: 16px; padding: 10px 0; }
.past .hour { flex: none; width: 56px; color: var(--mute); font-variant-numeric: tabular-nums; }
.past .what { display: flex; flex-direction: column; gap: 1px; min-width: 0; overflow-wrap: anywhere; }
.past .deed { font-size: 15px; line-height: 1.4; } .past .deed b { font-weight: 600; }
.exchange { margin: 0 0 12px 72px; padding: 12px 16px; border-radius: 8px; background: var(--card); display: flex; flex-direction: column; gap: 10px; }
.exchange div div { white-space: pre-wrap; overflow-wrap: anywhere; }
.byproject a { display: flex; justify-content: space-between; align-items: center; min-height: 40px; padding: 0 12px; margin: 0 -12px;
  border-radius: 8px; color: var(--ink); }
.byproject a[aria-current] { background: var(--card); font-weight: 600; }
@media (max-width: 640px) { .byproject { display: none; } .pills { flex-wrap: nowrap; overflow-x: auto; margin: 0 -16px; padding: 0 16px 4px; }
  .filters input[type=search] { flex-basis: 100%; } .filters select { flex: 1; min-width: 0; } .filters .btn { flex-basis: 100%; min-height: 44px; }
  .past summary { flex-direction: column; gap: 0; } .past .hour { font-size: 13px; } .exchange { margin-left: 0; } }
"""


@dataclass(frozen=True)
class Asked:
    """Ce que dit l'adresse de la page."""
    q: str = ""
    family: str = "tout"
    group: str = ""
    role: str = ""
    status: str = ""
    before: str = ""


def address(asked: Asked) -> str:
    given = (("q", asked.q), ("voir", "" if asked.family == "tout" else asked.family), ("projet", asked.group), ("role", asked.role),
             ("etat", asked.status), ("avant", asked.before))
    query = urllib.parse.urlencode([(name, value) for name, value in given if value])
    return f"/historique?{query}" if query else "/historique"


def counted(n: int) -> str:
    return f"{n:,}".replace(",", "\u202f")


# ---------- Ce qui a été cherché, montré dans le texte

def pattern(words: list[str]) -> re.Pattern | None:
    """Ces mots et leurs formes voisines (« facture » pour « factures »), dans un texte plié."""
    stems = [re.escape(word if len(word) <= 5 else word[:-2]) for word in words if len(word) > 1]
    return re.compile(rf"\b(?:{'|'.join(stems)})\w*") if stems else None


def hits(text: str, wanted: re.Pattern | None) -> list[tuple[int, int]]:
    folded = plain(text)
    return [one.span() for one in wanted.finditer(folded)] if wanted and len(folded) == len(text) else []


def marked(text: str, wanted: re.Pattern | None) -> str:
    out, at = [], 0
    for start, end in hits(text, wanted):
        out += [esc(text[at:start]), f"<mark>{esc(text[start:end])}</mark>"]
        at = end
    return "".join(out) + esc(text[at:])


def passage(one: dict, wanted: re.Pattern | None) -> str:
    """Ce qui s'en retient ; ou l'endroit où un mot cherché se trouve, s'il n'est ni là ni dans le sujet."""
    result = excerpt(one["result"] or "", RESULT)
    if wanted and not hits(one["subject"], wanted) and not hits(result, wanted):
        for text in (message["text"] or "" for message in one["messages"]):
            if found := hits(text, wanted):
                start, end = max(0, found[0][0] - AROUND), found[0][1] + AROUND
                return f"{'…' if start else ''}{text[start:end].strip()}{'…' if end < len(text) else ''}"
    return result


# ---------- Une ligne

def sent_to(one: dict) -> str:
    to = one["to"] or {}
    if one["assignee"]:
        return actor(one["assignee"])
    return "tous" if "all" in to else f"tout le groupe {group_label(to['group'])}" if "group" in to else actor(to.get("actor"))


def deed(one: dict) -> tuple[str, str]:
    """Qui a agi, et ce qu'il a fait ; le sujet suit."""
    if one["kind"] == "info":
        return one["author"], f"écrit à {sent_to(one)}"
    by = next((message["author"] or "yah" for message in reversed(one["messages"]) if message["kind"] in STATUS_LABELS), one["assignee"])
    if one["status"] == "faite":
        return by, f"répondu à {actor(one['author'])}" if one["assignee"] == PERSON else "fini"
    return by, "renoncé à" if by == one["assignee"] else "retiré"


def about(one: dict) -> str:
    """Où, pour qui, en combien de temps."""
    said = [] if one["home"] is None else [group_label(one["home"])]
    if one["kind"] == "demande":
        if one["author"] != one["assignee"] and one["assignee"] != PERSON:
            said.append(f"demandé par {actor(one['author'])}")
        said.append(f"en {span((one['closedAt'] - one['at']) / 1000)}")
    return " · ".join(said)


def exchange(one: dict, wanted: re.Pattern | None) -> str:
    shown = "".join(
        f'<div><span class="small"><b>{esc(actor(message["author"]))}</b> <span class="muted">'
        f'{esc(" · ".join(filter(None, (moment(message["at"]), gesture_of(message)))))}</span></span>'
        f'{f"<div>{marked(excerpt(message["text"], MESSAGE), wanted)}</div>" if message["text"] else ""}</div>'
        for message in one["messages"] if message["kind"] != "rangee")
    return f'<div class="exchange">{shown}<a class="small" href="{demand_link(one)}">Ouvrir l\'échange ›</a></div>'


def line(one: dict, wanted: re.Pattern | None) -> str:
    who, done = deed(one)
    name, has = ("Tu", "as") if who == PERSON else (actor(who), "a")
    if done == "écrit à toi":
        has, done = "t'a", "écrit"
    hour = datetime.fromtimestamp(placed(one) / 1000, settings.timezone()).strftime("%H:%M")
    result = passage(one, wanted)
    return (f'<li><details><summary><span class="hour">{hour}</span><span class="what"><span class="deed"><b>{marked(name, wanted)}</b> {esc(has)} {marked(done, wanted)} « {marked(one["subject"], wanted)} »</span>'
            f'{f"<span>{marked(result, wanted)}</span>" if result and result != one["subject"] else ""}'
            f'<span class="small muted">{"".join(f"{marked(part, wanted)} · " for part in (about(one),) if part)}{number(one)}</span></span></summary>'
            f'{exchange(one, wanted)}</details></li>')


def placed(one: dict) -> int:
    return one["closedAt"] or one["at"]


def day_said(day) -> tuple[str, str]:
    today = datetime.now(settings.timezone()).date()
    full = f"{WEEKDAYS[day.weekday()]} {'1er' if day.day == 1 else day.day} {MONTHS[day.month - 1]}{'' if day.year == today.year else f' {day.year}'}"
    near = {today: "Aujourd'hui", today - timedelta(days=1): "Hier"}.get(day)
    return (near, full) if near else (full.capitalize(), "")


def days(found: list[dict], wanted: re.Pattern | None) -> str:
    by_day: dict = {}
    for one in found:
        by_day.setdefault(datetime.fromtimestamp(placed(one) / 1000, settings.timezone()).date(), []).append(one)
    return "".join(
        f'<section><div class="head" style="gap: 10px"><h2>{esc(title)}</h2><span class="small muted">{esc(full)}</span></div>'
        f'<ul class="past">{"".join(line(one, wanted) for one in items)}</ul></section>'
        for day, items in by_day.items() for title, full in (day_said(day),))


# ---------- Les filtres

def options(names: list[str], chosen: str, empty: str, label=lambda name: name) -> str:
    return f'<option value="">{empty}</option>' + "".join(
        f'<option value="{esc(name)}"{" selected" if name == chosen else ""}>{esc(label(name))}</option>' for name in names)


def filters(asked: Asked, tally: dict, groups: list[str]) -> str:
    first = replace(asked, before="")
    pills = ""
    for name, (family, label) in FAMILIES.items():
        n = sum(count for (one, home), count in tally.items() if family in (None, one) and asked.group in ("", home))
        current = ' aria-current="page"' if name == asked.family else ""
        pills += f'<a class="pill" href="{esc(address(replace(first, family=name)))}"{current}>{esc(label)} <span title="aujourd\'hui">{counted(n)}</span></a>'
    kept = "".join(f'<input type="hidden" name="{name}" value="{esc(value)}">' for name, value in
                   (("voir", "" if asked.family == "tout" else asked.family), ("role", asked.role)) if value)
    of_role = (f'<p class="small" style="margin: 0">Seulement « {esc(asked.role)} » · '
               f'<a href="{esc(address(replace(first, role="")))}"><u>tous les agents</u></a></p>') if asked.role else ""
    return (f'<div class="filters"><form method="get" action="/historique" role="search">'
            f'<input class="field" type="search" name="q" value="{esc(asked.q)}" placeholder="Un mot, un agent, un numéro…" aria-label="Chercher dans l\'activité">'
            f'<select class="field" name="projet" aria-label="Groupe">{options(groups, asked.group, "Tous les groupes", group_label)}</select>'
            f'<select class="field" name="etat" aria-label="État">{options(list(STATES), asked.status, "Tous les états", STATES.__getitem__)}</select>'
            f'{kept}<button class="btn primary" type="submit">Chercher</button></form>'
            f'<nav class="pills" aria-label="Quoi montrer">{pills}</nav>{of_role}</div>')


def by_project(asked: Asked, tally: dict) -> str:
    family, homes = FAMILIES[asked.family][0], {}
    for (one, home), count in tally.items():
        if family in (None, one) and home is not None:
            homes[home] = homes.get(home, 0) + count
    links = "".join(
        f'<a href="{esc(address(replace(asked, before="", group="" if home == asked.group else home)))}"{" aria-current=\"true\"" if home == asked.group else ""}>'
        f'<span>{esc(group_label(home))}</span><span class="muted">{counted(count)}</span></a>'
        for home, count in sorted(homes.items(), key=lambda one: (-one[1], one[0])))
    return f'<aside class="byproject"><h2 class="label">Par groupe, aujourd\'hui</h2>{links}</aside>' if links else ""


def index(person, asked: Asked, found: list[dict], following: str | None, tally: dict, total: int | None, groups: list[str]) -> str:
    """`found` : les fils de cette page, avec leurs messages et `result` ; `tally` : les comptes du jour, par
    famille et projet ; `total` : combien répondent à la recherche, None sans recherche."""
    wanted = pattern(words_of(asked.q))
    said = "" if total is None else (f'<p class="muted" style="margin: 0">{counted(total)} trouvée{"s" if total > 1 else ""} pour « {esc(asked.q)} »</p>')
    empty = "" if found else '<p style="margin: 0">Rien ne correspond. Essaie un autre mot, ou enlève un filtre.</p>'
    newer = f'<a class="btn" href="{esc(address(replace(asked, before="")))}">Revenir au plus récent</a>' if asked.before else ""
    older = f'<a class="btn" href="{esc(address(replace(asked, before=following)))}">Plus ancien ›</a>' if following else ""
    body = (f'<div><h1>Activité</h1><p class="lead">Ce que tes agents et toi avez fini, répondu ou écrit, le plus récent d\'abord.</p></div>'
            f'{filters(asked, tally, groups)}<div class="split"><div class="main" style="display: flex; flex-direction: column; gap: 24px">'
            f'{said}{empty}{days(found, wanted)}{f"<div class=\"actions\">{newer}{older}</div>" if newer or older else ""}</div>{by_project(asked, tally)}</div>')
    return shell("Activité · yah", person, body, "historique", style=STYLE, searches=False)
