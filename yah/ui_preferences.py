"""Le rendu HTML des réglages (routes/preferences.py). Mêmes règles que ui.py : tout est échappé, aucun script."""
from .preferences import Rules
from .ui import crumbs, esc, shell, when

COLOURS = {"high": "rouge", "medium": "orange", "low": "aucune"}
# Par section : (champ, ce qu'il règle, l'unité ou une précision).
SECTIONS = (
    ("Dates des tâches", "", (
        ("noticeDays", "Sans rappel, une tâche revient et se colore avant son échéance", "jours avant"),
        ("morning", "Heure à laquelle les rappels arrivent", "h"))),
    ("Couleur d'une tâche à faire maintenant", "Avant son rappel, une tâche n'a pas de couleur. Le rouge remonte aussi en tête du centre des sessions.", (
        ("p1Reached", "P1 dont la date est arrivée", ""), ("p1Undated", "P1 sans date", ""),
        ("p2Reached", "P2 dont la date est arrivée", ""), ("p2Undated", "P2 sans date", ""))),
    ("Toujours en rouge", "Quelle que soit la priorité, même avant le rappel.", (
        ("redDue", "Échéance du jour ou dépassée", ""), ("redStarred", "Tâche à étoile", ""), ("redBlocking", "Tâche qui bloque quelqu'un", ""))),
    ("Sessions", "", (
        ("restMinutes", "Une session est dite « au repos depuis » après", "minutes"),
        ("infoWakes", "Une info entre sessions, ou un message dans une demande seulement suivie, réveille la session", ""),
        ("screenMinutes", "L'écran en direct s'arrête seul après", "minutes"))),
)
LABELS = {name: label for _, _, fields in SECTIONS for name, label, _ in fields}
STYLE = """
.rule { display: flex; align-items: center; justify-content: space-between; gap: 16px; min-height: 52px; padding: 4px 0; border-top: 1px solid var(--hair); }
.rule .field { width: auto; min-height: 44px; font-size: 16px; } .rule input[type=number] { width: 84px; } .rule input[type=checkbox] { width: 22px; height: 22px; }
.rule .in { display: flex; align-items: center; gap: 10px; flex: none; }
"""


def said(value: object) -> str:
    if isinstance(value, bool):
        return "oui" if value else "non"
    return COLOURS.get(value, str(value)) if isinstance(value, str) else str(value)


def control(name: str, value: object) -> str:
    if isinstance(value, bool):
        return f'<input type="checkbox" id="{name}" name="{name}" value="1"{" checked" if value else ""}>'
    if isinstance(value, str):
        options = "".join(f'<option value="{key}"{" selected" if key == value else ""}>{label}</option>' for key, label in COLOURS.items())
        return f'<select class="field" id="{name}" name="{name}">{options}</select>'
    bounds = Rules.model_json_schema()["properties"][name]
    return f'<input class="field" type="number" id="{name}" name="{name}" value="{value}" min="{bounds["minimum"]}" max="{bounds["maximum"]}" required>'


def page(person, rules: Rules, version: int, history: list[dict], note: str = "") -> str:
    sections = "".join(
        f'<section><h2>{esc(title)}</h2>{f"<p class=\"small muted\" style=\"margin: 4px 0 8px\">{esc(hint)}</p>" if hint else ""}'
        + "".join(f'<div class="rule"><label for="{name}">{esc(label)}</label><span class="in">{control(name, getattr(rules, name))}'
                  f'{f"<span class=\"small muted\">{esc(unit)}</span>" if unit else ""}</span></div>' for name, label, unit in fields)
        + "</section>" for title, hint, fields in SECTIONS)
    changes = "".join(
        f'<li><span>{"<br>".join(f"{esc(LABELS[name])} : {esc(said(old))} → <b>{esc(said(new))}</b>" for name, old, new in one["changes"])}'
        f'<br><span class="muted">{esc(one["who"])} · {esc(when(one["at"]))}</span></span></li>' for one in history)
    body = (f'{crumbs(("Équipe", "/equipe"), ("Réglages", None))}<div><h1>Réglages</h1>'
            f'<p class="lead">Ils valent pour toutes tes machines, dès l\'enregistrement.</p></div>{note}'
            f'<div class="split"><form class="main" method="post" action="/reglages" style="display: flex; flex-direction: column; gap: 28px">'
            f'<input type="hidden" name="version" value="{version}">{sections}'
            f'<div class="actions"><button class="btn primary" type="submit" style="min-height: 44px">Enregistrer</button></div></form>'
            f'<aside><h2 class="label">Derniers changements</h2>'
            f'{f"<ul class=\"history\">{changes}</ul>" if changes else "<p class=\"small muted\">Aucun : ce sont les valeurs de départ.</p>"}'
            f'<h2 class="label" style="margin-top: 24px">Sur chaque machine</h2><p class="small muted">Les projets dont l\'écran et les conversations se montrent '
            f'ici se règlent sur la machine elle-même, dans <code>~/.config/yah/local.json</code>, jamais depuis ce site.</p></aside></div>')
    return shell("Réglages · yah", person, body, "", style=STYLE)
