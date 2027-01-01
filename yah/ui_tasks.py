"""Le rendu HTML des tâches : la matrice (priorité × moment), la liste d'une case, et les dates d'une demande
(routes/tasks.py). Mêmes règles que ui.py, tout est échappé, aucun script ; colonnes et urgence : agenda.py."""
import datetime
import urllib.parse

from . import agenda
from .preferences import current
from .rules import PERSON
from .tasks import moved
from .ui import actor, age, crumbs, esc, history_link, lasting, number, shell
from .ui_demands import (
    closed_line, days_left, heat, line, marks, ref_said, returns_said, short, star_button, step_said, view, waited,
)

PRIORITIES = ("P1", "P2", "P3")
COLUMNS = {"now": ("Maintenant", "à faire tout de suite"), "dated": ("À une date", "revient seule ce jour-là"),
           "later": ("Plus tard", "sans date : à quelqu'un d'y penser")}
HINTS = {
    ("P1", "now"): "À faire maintenant. Celles dont le jour est venu remontent dans le centre des sessions ; les autres restent sans couleur.",
    ("P1", "dated"): "Rien à faire aujourd'hui. Le jour du rappel, elles passent seules en « maintenant ».",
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
.halted { padding: 14px 18px 4px; border-radius: 16px; background: var(--bad-bg); } .halted .btn { background: var(--desk); } .halted .line { align-items: center; }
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
.urgent { display: inline-flex; align-items: center; gap: 10px; min-height: 44px; font-weight: 600; cursor: pointer; } .urgent input { width: 20px; height: 20px; margin: 0; accent-color: var(--primary); }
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


def task_line(one: dict, rest: str, is_paired: bool = False) -> str:
    """`is_paired` : à deux, l'autre porteur se dit aussi."""
    pair = f'avec {esc(actor(one["partner"]))}' if is_paired and one["partner"] else ""
    said = " · ".join(filter(None, (number(one), esc(one["assignee"]), pair, step_said(one), esc(why(one)), rest, ref_said(one))))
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
        title, hint = "Chez quelqu'un d'extérieur", "Un agent les suit, mais c'est quelqu'un d'autre qui doit avancer."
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
            f'chez {roles} agent{"s" if roles > 1 else ""}.')


def page(person, rows: list[dict], picked: str, rests: dict[int, str]) -> str:
    total = len(rows)
    lead = f'{total} ouverte{"s" if total > 1 else ""}, tous groupes. {rising_said(rows, "/taches")}' if total else "Aucune tâche ouverte."
    body = f'{crumbs(("Groupes", "/equipe"), ("Toutes les tâches", None))}<div><h1>Toutes les tâches</h1><p class="lead">{lead}</p></div>{matrix(rows, "/taches", picked, rests)}'
    return shell("yah · tâches", person, body, "taches", style=STYLE)


def found(rows: list[dict], query: str, more: bool, rests: dict[int, str]) -> str:
    """Les demandes ouvertes que trouve la recherche du haut de page, et le chemin vers celles qui sont closes."""
    items = "".join(task_line(one, rests.get(one["id"], "")) for one in rows)
    count = f'{"les " if more else ""}{len(rows)}{" plus récentes" if more else ""}'
    closed = f'<a href="{esc(history_link(q=query))}">Chercher aussi dans ce qui est clos</a>'
    listed = f'<ul class="items tasks">{items}</ul>' if items else '<p class="muted">Aucune tâche ouverte ne correspond.</p>'
    return (f'<section><div class="head"><h2>Tâches ouvertes</h2><span class="small muted">{count}</span></div>{listed}'
            f'<p class="small">{closed}</p></section>')


def of_project(group: str, names: list[str], rows: list[dict], closed: list[dict], more: bool, rests: dict[int, str], doing: set[int], stopped: list, people: list[str]) -> str:
    """Toutes les demandes ouvertes d'un groupe, par ce qu'elles deviennent : celles qui attendent la personne, celles à l'arrêt, ce que ses
    agents font, feront, et attendent d'ailleurs. `names` : ses rôles ; `rows` : ce qu'ils portent ou ont demandé ; `doing` : leurs tâches en
    cours ; `stopped` : celles à l'arrêt (awaiting.py) ; `closed` : les dernières closes, `more` s'il y en a d'autres ;
    `people` : les personnes du groupe, elle comprise, vide tant que personne d'autre n'y entre."""
    halted = {one.id: one for one in stopped}
    mine = sorted((one for one in rows if one["assignee"] in names), key=order)
    asked = [one for one in rows if one["assignee"] == PERSON]
    others = [one for one in rows if one["assignee"] not in (*names, *people, PERSON)]
    held = sorted((one for one in rows if one["assignee"] in people and one["assignee"] != PERSON), key=order)
    left = [one for one in mine if one["id"] not in halted]

    def tasks(title: str, found: list[dict], is_folded: bool = False) -> str:
        return view(title, [task_line(one, rests.get(one["id"], ""), bool(people)) for one in found], is_folded=is_folded) if found else ""
    red = "".join(halted_line(one, halted[one["id"]].since) for one in mine if one["id"] in halted)
    lists = "".join((
        view("Attendent ta réponse", [line(one, f"de {actor(one['partner'] if people and one['partner'] else one['author'])}", f"ouverte {age(one['at'])}") for one in asked]) if asked else "",
        f'<section class="halted"><h2 class="label st-fail">À l\'arrêt <span>{len(halted)}</span></h2><ul class="items tasks">{red}</ul></section>' if red else "",
        tasks("Chez une personne", held),
        tasks("En cours", [one for one in left if one["id"] in doing]),
        tasks("À faire", [one for one in left if one["id"] not in doing and one["column"] == "now"]),
        tasks("À une date", [one for one in left if one["id"] not in doing and one["column"] == "dated"]),
        tasks("Plus tard", [one for one in left if one["id"] not in doing and one["column"] == "later"], is_folded=True),
        tasks("Chez quelqu'un d'extérieur", [one for one in left if one["id"] not in doing and one["column"] is None]),
        view("Attendues d'un autre groupe", [waited(one, one["author"] or "") for one in others]) if others else "",
        view("Fini récemment", [closed_line(one, one["assignee"]) for one in closed], is_folded=True) if closed else ""))
    if more:
        lists += f'<p class="small" style="margin: 0"><a href="{esc(history_link(group=group))}">Tout ce qui est fini ›</a></p>'
    return lists or '<p class="muted" style="margin: 0">Aucune tâche pour l\'instant.</p>'


def halted_line(one: dict, since: int) -> str:
    return (f'<li class="line"><span style="display: flex; flex-direction: column; min-width: 0; flex: 1"><a href="/demande/{one["id"]}">{esc(one["subject"])}</a>'
            f'<span class="small muted">{number(one)} · {esc(one["assignee"])} · <b class="st-fail">à l\'arrêt depuis {lasting(since)}</b>{"".join(f" · {said}" for said in (marks(one), step_said(one)) if said)}</span></span>'
            f'<form method="post" action="/demande/{one["id"]}/relancer" style="margin: 0"><button class="btn" type="submit" style="min-height: 44px">Relancer</button></form>{star_button(one)}</li>')


# ---------- Les dates d'une demande ----------

def moment_said(one: dict) -> tuple[str, str]:
    """Ce qui l'attend, en une phrase, et ce qui s'y ajoute."""
    back = short(one["returnsOn"]) if one["returnsOn"] else ""
    if one["column"] == "now":
        return "À faire maintenant.", f"Le prochain rappel, le {back}, reste prévu." if back else ""
    if one["column"] == "later":
        return "Sans date, elle ne reviendra que si quelqu'un y pense.", ""
    first = (f"Revient le {back} vers {current().morning} h." if one["reminders"] else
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
    # Décochée, la case rend la demande au rang que son agent lui avait donné : le premier « priority » reçu compte.
    is_urgent = one["priority"] == "P1"
    urgent = (f'<label class="urgent"><input type="checkbox" name="priority" value="P1"{" checked" if is_urgent else ""}> Urgente</label>'
              f'<input type="hidden" name="priority" value="{"" if is_urgent else one["priority"] or ""}">')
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
            f'{urgent}</div></div>'
            f'<div class="actions"><button class="btn primary" type="submit" style="min-height: 44px">Enregistrer</button>'
            f'<b class="{"st-fail" if rises else "muted"}">{"Remonte dans le centre des sessions" if rises else "Ne remonte pas dans le centre"}</b></div>'
            f'<p class="small muted" style="margin: 0">« Plus tard » retire les rappels et l\'échéance.</p></form>')


def wished(one: dict, when: str, due: datetime.date | None, added: datetime.date | None, dropped: str) -> dict:
    """Ce que le formulaire change dans la demande `one` (en-tête et `column`) : les champs d'un PATCH, sans ceux
    qui restent pareils. Une date donnée à une demande « plus tard » la rend datée ; choisir « plus tard » retire ses dates."""
    reminders = {datetime.date.fromisoformat(day) for day in one["reminders"] if day != dropped} | ({added} if added else set())
    if when == "later" and one["column"] == "later" and (added or due):
        when = "dated"
    if due and when != "later":
        reminders = {day for day in reminders if day <= due or day == added}
    if when == "dated" and not reminders and not due and dropped:
        when = "later"
    return moved(one, when, due, sorted(reminders))
