"""Le rendu HTML des tâches : la matrice (priorité × moment), la liste d'une case, et les dates d'une demande
(routes/tasks.py). Mêmes règles que ui.py, tout est échappé, aucun script ; colonnes et urgence : agenda.py."""
import datetime
import urllib.parse

from . import agenda
from .preferences import current
from .rules import PERSON
from .ui import actor, age, esc, history_link, number, project_link, shell
from .ui_demands import (
    closed_line, days_left, heat, line, ref_said, returns_said, short, star_button, step_said, view, waited,
)

PRIORITIES = ("P1", "P2", "P3")
COLUMNS = {"now": ("Now", "à faire maintenant"), "dated": ("Daté", "revient seule à sa date"),
           "later": ("Plus tard", "sans date : à quelqu'un d'y penser")}
HINTS = {
    ("P1", "now"): "À faire maintenant. Celles dont le jour est venu remontent dans le centre des sessions ; les autres restent sans couleur.",
    ("P1", "dated"): "Rien à faire aujourd'hui. Le jour du rappel, elles passent seules en Now.",
    ("P1", "later"): "Importantes, mais rien ne les fera revenir : donne-leur une date, ou passe-les en P2.",
    ("P2", "now"): "À faire après les P1. Elles ne remontent que si elles pressent.",
    ("P2", "later"): "Sans date : elles attendent que quelqu'un y pense.",
    ("P3", "now"): "Avec celles qui n'ont pas de priorité. Elles ne remontent que si elles pressent.",
    ("P3", "later"): "Le fond du tiroir : rien ne presse.",
}
DATED = "Elles reviennent seules à leur date."


def case_of(priority: str, column: str) -> str:
    return f"{priority}-{column}".lower()


CASES = {case_of(priority, column): (priority, column) for priority in PRIORITIES for column in COLUMNS}
# Les deux listes qui ne sont pas une case.
RISING, OUTSIDE = "remontent", "dehors"
LISTS = frozenset({*CASES, RISING, OUTSIDE})
SHOWN = 2

STYLE = """
.matrix { width: 100%; table-layout: fixed; border-collapse: separate; border-spacing: 0; }
.matrix th { text-align: left; font-weight: 400; vertical-align: top; padding: 0 8px 8px 0; } .matrix tr > :first-child { width: 10%; }
.matrix th b { font-size: 15px; } .matrix tbody th { padding-top: 14px; } .matrix tbody th b { font-size: 17px; }
.matrix td { vertical-align: top; padding: 0 8px 8px 0; height: 1px; } .matrix td:last-child, .matrix th:last-child { padding-right: 0; }
.cell { display: flex; flex-direction: column; gap: 6px; height: 100%; min-height: 112px; padding: 14px; border: 1px solid var(--bd); border-radius: 8px;
  color: var(--ink); overflow-wrap: anywhere; }
.cell:hover { text-decoration: none; background: var(--card); }
.cell[aria-current] { border-color: var(--ink); box-shadow: inset 0 0 0 1px var(--ink); background: var(--card); }
.cell .n { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; font-size: 13px; font-weight: 600; }
.cell .n b { font-size: 26px; line-height: 1; letter-spacing: -.02em; } .cell .s { font-size: 13px; line-height: 1.35; color: var(--mute); }
.tasks > li { padding-top: 10px; padding-bottom: 10px; } .tasks a { font-weight: 600; font-size: 15px; overflow-wrap: anywhere; } .tasks .small a { font-weight: 400; font-size: 13px; }
@media (max-width: 640px) { .cell { min-height: 76px; padding: 10px; } .cell .s, .cell .n span, .matrix thead span { display: none; }
  .matrix tr > :first-child { width: 46px; } }
"""

FORM_STYLE = """
.when { display: flex; flex-direction: column; gap: 20px; margin: 0; padding: 20px 0; border-top: 1px solid var(--hair); border-bottom: 1px solid var(--hair); }
.moments { display: flex; gap: 4px; padding: 4px; border-radius: 999px; background: var(--card); border: 0; margin: 0; }
.moments label { flex: 1 1 0; display: flex; align-items: center; justify-content: center; min-height: 44px; border-radius: 999px; font-weight: 600; cursor: pointer; }
.moments input { position: absolute; opacity: 0; width: 1px; height: 1px; }
.moments label:has(:checked) { background: var(--primary); color: var(--on); } .moments label:has(:focus-visible) { outline: 2px solid var(--ink); outline-offset: 2px; }
.dates { display: flex; flex-wrap: wrap; gap: 24px 32px; } .dates > div { flex: 1 1 260px; display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
.dates h2 { margin: 0; font-size: 15px; } .dates .field { width: auto; min-height: 44px; font-size: 16px; }
.reminder { display: inline-flex; align-items: center; height: 44px; padding-left: 14px; border-radius: 999px; background: var(--card); font-weight: 600; }
.reminder button { width: 44px; height: 44px; border: 0; background: none; cursor: pointer; font-size: 18px; }
.unseen { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
"""


def priority_of(one: dict) -> str:
    """Sans priorité, une demande compte avec les P3."""
    return one["priority"] or "P3"


def is_rising(one: dict) -> bool:
    return one["urgency"] == "high"


def due_words(one: dict) -> str:
    left = days_left(one)
    if left is None:
        return ""
    return (f"en retard, à rendre le {short(one['due'])}" if left < 0 else "à rendre aujourd'hui" if left == 0
            else f"échéance {short(one['due'])}")


def why(one: dict) -> str:
    """Ce qui la situe, sous son sujet : ce qui presse d'abord, puis ses dates, puis son âge."""
    blocks = f"bloque {actor(one['author'])}" if one["blocking"] else ""
    said = [one["owner"] and f"attend {one['owner']}", blocks, returns_said(one), due_words(one)]
    if not any(said):
        said = ["" if one["priority"] else "sans priorité", f"ouverte {age(one['at'])}"]
    return " · ".join(filter(None, said))


def order(one: dict) -> tuple:
    """Dans une case : ce qui remonte, puis la première à revenir ou à rendre, puis la plus ancienne."""
    return (not is_rising(one), not one["starred"], one["returnsOn"] or one["due"] or "9999", one["id"])


def task_line(one: dict, rest: str) -> str:
    said = " · ".join(filter(None, (number(one), esc(one["assignee"]), step_said(one), esc(why(one)), rest, ref_said(one))))
    return (f'<li class="line demand {heat(one)}"><span style="display: flex; flex-direction: column; min-width: 0; flex: 1">'
            f'<a href="/demande/{one["id"]}">{esc(one["subject"])}</a><span class="small muted">{said}</span></span>{star_button(one)}</li>')


def link(base: str, case: str) -> str:
    path, _, anchor = base.partition("#")
    return f"{path}?{urllib.parse.urlencode({'case': case})}{f'#{anchor}' if anchor else ''}"


def noted(priority: str, column: str, total: int, rising: int) -> str:
    """Ce qui est dit à côté du nombre `total` d'une case, dont `rising` remontent."""
    if priority == "P1" and column == "later":
        return "<span>à trancher : une date, ou P2</span>"
    if not rising:
        return ""
    verb = "remontent" if rising > 1 else "remonte"
    return f'<span class="st-fail">{f"{verb} dans le centre" if rising == total else f"{rising} {verb}"}</span>'


def cell(items: list[dict], priority: str, column: str, base: str, picked: str) -> str:
    case, rising = case_of(priority, column), sum(map(is_rising, items))
    heats = set(map(heat, items))
    colour = "st-fail" if "fail" in heats else "st-wait" if "wait" in heats else ""
    subjects = "".join(f'<span class="s">{esc(" · ".join(filter(None, (one["subject"], returns_said(one) if column == "dated" else ""))))}</span>'
                       for one in items[:SHOWN])
    plural = "s" if len(items) > 1 else ""
    return (f'<td><a class="cell" href="{esc(link(base, case))}"{" aria-current=\"true\"" if case == picked else ""} '
            f'aria-label="{priority}, {COLUMNS[column][0]} : {len(items)} tâche{plural}">'
            f'<span class="n"><b class="{colour}">{len(items)}</b>{noted(priority, column, len(items), rising) if items else ""}</span>{subjects}</a></td>')


def matrix(rows: list[dict], base: str, picked: str, rests: dict[int, str]) -> str:
    """La matrice de ces demandes (en-têtes, avec leur `column`), puis la liste choisie. `base` : l'adresse de la page ;
    `picked` : une case, RISING ou OUTSIDE, sinon la première case pleine ; `rests` : par demande en cours, pourquoi elle n'avance pas."""
    placed = {case: sorted((one for one in rows if (priority_of(one), one["column"]) == pair), key=order) for case, pair in CASES.items()}
    lists = {**placed, RISING: sorted(filter(is_rising, rows), key=order), OUTSIDE: sorted((one for one in rows if one["column"] is None), key=order)}
    if picked not in lists:
        picked = next((case for case, items in placed.items() if items), next(iter(CASES)))
    head = "".join(f'<th scope="col"><b>{name}</b><br><span class="small muted">{esc(hint)}</span></th>' for name, hint in COLUMNS.values())
    body = "".join(f'<tr><th scope="row"><b>{priority}</b></th>'
                   f'{"".join(cell(placed[case_of(priority, column)], priority, column, base, picked) for column in COLUMNS)}</tr>' for priority in PRIORITIES)
    bare = sum(1 for one in rows if one["priority"] is None and one["column"])
    notes = [f"P3 compte aussi {'la tâche' if bare == 1 else f'les {bare} tâches'} sans priorité." if bare else ""]
    if outside := len(lists[OUTSIDE]):
        notes.append(f'<a href="{esc(link(base, OUTSIDE))}">{outside} attend{"ent" if outside > 1 else ""} quelqu\'un d\'extérieur ›</a>')
    note = " ".join(filter(None, notes))
    return (f'<div><table class="matrix"><thead><tr><td></td>{head}</tr></thead><tbody>{body}</tbody></table>'
            f'{f"<p class=\"small muted\" style=\"margin: 4px 0 0\">{note}</p>" if note else ""}</div>{listed(picked, lists[picked], rests)}')


def listed(picked: str, items: list[dict], rests: dict[int, str]) -> str:
    if picked == RISING:
        title, hint = "Ce qui remonte", "Tu y tiens, elles bloquent quelqu'un, leur échéance est là, ou ce sont des P1 à faire maintenant."
    elif picked == OUTSIDE:
        title, hint = "Chez quelqu'un d'extérieur", "Un rôle les suit, mais c'est quelqu'un d'autre qui doit avancer."
    else:
        priority, column = CASES[picked]
        title, hint = f"{priority} · {COLUMNS[column][0]}", HINTS.get((priority, column), DATED)
    count = f'{len(items)} tâche{"s" if len(items) > 1 else ""}'
    lines = "".join(task_line(one, rests.get(one["id"], "")) for one in items) or '<li class="line muted">Rien.</li>'
    return (f'<section><div class="head"><h2>{esc(title)}</h2><span class="small muted" style="margin-left: auto">{count}</span></div>'
            f'<p class="muted" style="margin: 10px 0 4px">{esc(hint)}</p><ul class="items tasks">{lines}</ul></section>')


def rising_said(rows: list[dict], base: str) -> str:
    rising = [one for one in rows if is_rising(one)]
    if not rising:
        return "Rien ne remonte dans le centre des sessions."
    roles = len({one["assignee"] for one in rising})
    many = len(rising) > 1
    return (f'<a href="{esc(link(base, RISING))}"><b class="st-fail">{len(rising)} remonte{"nt" if many else ""}</b></a> dans le centre des sessions, '
            f'chez {roles} rôle{"s" if roles > 1 else ""}.')


def page(person, rows: list[dict], picked: str, rests: dict[int, str]) -> str:
    total = len(rows)
    lead = f'{total} ouverte{"s" if total > 1 else ""}, tous projets. {rising_said(rows, "/taches")}' if total else "Aucune tâche ouverte."
    body = f'<div><h1>Tâches</h1><p class="lead">{lead}</p></div>{matrix(rows, "/taches", picked, rests)}'
    return shell("yah · tâches", person, body, "taches", style=STYLE)


def found(rows: list[dict], query: str, more: bool, rests: dict[int, str]) -> str:
    """Les demandes ouvertes que trouve la recherche du haut de page, et le chemin vers celles qui sont closes."""
    items = "".join(task_line(one, rests.get(one["id"], "")) for one in rows)
    count = f'{"les " if more else ""}{len(rows)}{" plus récentes" if more else ""}'
    closed = f'<a href="{esc(history_link(q=query))}">Chercher aussi dans ce qui est clos</a>'
    listed = f'<ul class="items tasks">{items}</ul>' if items else '<p class="muted">Aucune tâche ouverte ne correspond.</p>'
    return (f'<section><div class="head"><h2>Tâches ouvertes</h2><span class="small muted">{count}</span></div>{listed}'
            f'<p class="small">{closed}</p></section>')


def of_project(group: str, names: list[str], rows: list[dict], closed: list[dict], more: bool, rests: dict[int, str], picked: str) -> str:
    """Toutes les demandes ouvertes d'un projet : celles qui attendent la personne, la matrice de ce que ses rôles
    portent, et ce qu'ils attendent d'ailleurs. `names` : ses rôles ; `rows` : ce qu'ils portent ou ont demandé ; `closed` :
    les dernières closes, `more` s'il y en a d'autres."""
    mine = [one for one in rows if one["assignee"] in names]
    asked = [one for one in rows if one["assignee"] == PERSON]
    others = [one for one in rows if one["assignee"] not in (*names, PERSON)]
    base = f"{project_link(group)}#demandes"
    total = len(mine) + len(asked)
    said = f'{total} ouverte{"s" if total > 1 else ""}. {rising_said(mine, base)}' if total else "aucune ouverte"
    lists = "".join((
        view("Attendent ta réponse", [line(one, f"de {actor(one['author'])}", f"ouverte {age(one['at'])}") for one in asked]) if asked else "",
        matrix(mine, base, picked, rests) if mine else "",
        view("Attendues d'ailleurs", [waited(one, one["author"] or "") for one in others]) if others else "",
        view("Dernières closes", [closed_line(one, one["assignee"]) for one in closed]) if closed else ""))
    if more:
        lists += f'<p class="small" style="margin: 0"><a href="{esc(history_link(group=group))}">Tout l\'historique ›</a></p>'
    return (f'<section class="stack" id="demandes" style="gap: 24px"><div class="head"><h2>Demandes</h2><span class="small muted">{said}</span></div>'
            f'{lists}</section>')


# ---------- Les dates d'une demande ----------

def moment_said(one: dict) -> tuple[str, str]:
    """Ce qui l'attend, en une phrase, et ce qui s'y ajoute."""
    back = short(one["returnsOn"]) if one["returnsOn"] else ""
    if one["column"] == "now":
        return "À faire maintenant.", f"Le prochain rappel, le {back}, reste prévu." if back else ""
    if one["column"] == "later":
        return "Sans date, elle ne reviendra que si quelqu'un y pense.", ""
    first = (f"Revient en Now le {back} vers {current().morning} h." if one["reminders"] else
             f"Sans rappel, elle revient {current().noticeDays} jours avant l'échéance : le {back} vers {current().morning} h.")
    return first, "Si la session est fermée ce jour-là, sa machine la rouvre."


def when_form(one: dict) -> str:
    """Quand la faire : sa colonne, ses rappels, son échéance, sa priorité. Seulement pour une demande ouverte
    que porte un rôle, et que personne d'extérieur ne retient."""
    if one["status"] != "ouverte" or one["assignee"] == PERSON or one["column"] is None:
        return ""
    moments = "".join(f'<label><input type="radio" name="when" value="{column}"{" checked" if column == one["column"] else ""}>{name}</label>'
                      for column, (name, _) in COLUMNS.items())
    said, more = moment_said(one)
    reminders = "".join(f'<span class="reminder">{short(day)}<button type="submit" name="drop" value="{day}" aria-label="Retirer le rappel du {short(day)}">×</button></span>'
                        for day in one["reminders"]) or '<span class="muted">Aucun</span>'
    first, last = agenda.first_day().isoformat(), f' max="{one["due"]}"' if one["due"] else ""
    priorities = "".join(f'<option value="{value}"{" selected" if value == (one["priority"] or "") else ""}>{name}</option>'
                         for value, name in (("", "Aucune (compte en P3)"), *((p, p) for p in PRIORITIES)))
    rises = is_rising(one)
    return (f'<form class="when" method="post" action="/demande/{one["id"]}/quand"><input type="hidden" name="version" value="{one["version"]}">'
            # La touche Entrée prend le premier bouton : sans celui-ci, elle retirerait un rappel.
            f'<button class="unseen" type="submit" tabindex="-1" aria-hidden="true">Enregistrer</button>'
            f'<div><fieldset class="moments"><legend class="unseen">Quand</legend>{moments}</fieldset>'
            f'<p style="margin: 12px 0 0; font-size: 17px; font-weight: 600">{esc(said)}</p>{f"<p class=\"muted\" style=\"margin: 2px 0 0\">{esc(more)}</p>" if more else ""}</div>'
            f'<div class="dates"><div><h2>Rappels</h2><span class="small muted">Quand s\'en occuper à nouveau</span>'
            f'<div class="actions" style="gap: 8px">{reminders}</div><div class="actions" style="gap: 8px"><label class="unseen" for="reminder">Nouveau rappel</label>'
            f'<input class="field" id="reminder" type="date" name="reminder" min="{first}"{last}><button class="btn" type="submit" style="min-height: 44px">Ajouter</button></div></div>'
            f'<div><h2><label for="due">Échéance</label></h2><span class="small muted">Quand ce doit être fini</span>'
            f'<input class="field" id="due" type="date" name="due" value="{one["due"] or ""}">'
            f'<h2 style="margin-top: 12px"><label for="priority">Priorité</label></h2><select class="field" id="priority" name="priority">{priorities}</select></div></div>'
            f'<div class="actions"><button class="btn primary" type="submit" style="min-height: 44px">Enregistrer</button>'
            f'<b class="{"st-fail" if rises else "muted"}">{"Remonte dans le centre des sessions" if rises else "Ne remonte pas dans le centre"}</b></div>'
            f'<p class="small muted" style="margin: 0">« Plus tard » retire les rappels et l\'échéance.</p></form>')


def wished(one: dict, when: str, due: datetime.date | None, added: datetime.date | None, dropped: str) -> dict:
    """Ce que le formulaire change dans la demande `one` (en-tête et `column`) : les champs d'un PATCH, sans ceux
    qui restent pareils. Une date donnée à une demande « plus tard » la rend datée ; choisir « plus tard » retire ses dates."""
    reminders = {datetime.date.fromisoformat(day) for day in one["reminders"] if day != dropped} | ({added} if added else set())
    had = datetime.date.fromisoformat(one["due"]) if one["due"] else None
    if when == "later" and one["column"] == "later" and (added or due):
        when = "dated"
    if when == "later":
        due, reminders = None, set()
    if due:
        reminders = {day for day in reminders if day <= due or day == added}
    if when == "dated" and not reminders and not due:
        if not dropped:
            raise ValueError("choisis un rappel ou une échéance")
        when = "later"
    queue = "now" if when == "now" else "later"
    changes: dict[str, object] = {}
    if when != one["column"] and queue != one["queue"]:
        changes["queue"] = queue
    if due != had:
        changes["due"] = due
    if sorted(reminders) != [datetime.date.fromisoformat(day) for day in one["reminders"]]:
        changes["reminders"] = sorted(reminders)
    return changes
