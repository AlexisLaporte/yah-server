"""Le rendu HTML des étapes d'une demande, sur sa page : mêmes règles que ui.py, tout est échappé, aucun script."""
from . import progress
from .rules import PERSON
from .ui import actor, esc, number

STYLE = """
.steps { list-style: none; margin: 0; padding: 0; } .steps li { display: grid; grid-template-columns: 18px minmax(0, 1fr) auto; gap: 4px 10px; padding: 10px 0; border-top: 1px solid var(--hair); }
.steps li:first-child { border-top: 0; } .steps a { font-weight: 600; overflow-wrap: anywhere; } .steps .dot { margin-top: 7px; }
.gauge { height: 4px; border-radius: 2px; background: var(--hair); overflow: hidden; } .gauge i { display: block; height: 100%; background: var(--run); }
"""
DOTS = {"working": "run", "waiting": "wait", "idle": "off", "dropped": "idle"}
TEXTS = {"working": "st-run", "waiting": "st-wait"}


def item(step: dict, roles: dict[str, dict]) -> str:
    tone, said = progress.of(step, roles)
    sign = '<span class="st-run" aria-hidden="true">✓</span>' if tone == "done" else f'<span class="dot {DOTS[tone]}" aria-hidden="true"></span>'
    state = f'<b class="{TEXTS[tone]}">{esc(said)}</b>' if tone in TEXTS else esc(said)
    blocks = '<b class="st-fail">bloquante</b> · ' if step["blocking"] and step["status"] == "ouverte" else ""
    result = f'<br>{esc(step["result"])}' if step.get("result") else ""
    return (f'<li>{sign}<span><a href="/demande/{step["id"]}">{esc(step["subject"])}</a><br><span class="small muted">{number(step)} · {blocks}{state}{result}</span></span>'
            f'<span class="small muted">{esc(step["assignee"])}</span></li>')


def section(one: dict, roles: dict[str, dict], names: list[str]) -> str:
    """Les étapes de cette demande, et de quoi en ajouter une tant qu'elle est ouverte ; ou l'ensemble dont elle est une étape."""
    if whole := one["partOf"]:
        return (f'<p class="small" style="margin: 0">Étape de <a href="/demande/{whole["id"]}"><b>{esc(whole["subject"])}</b></a>, '
                f'chez {esc(actor(whole["assignee"]))}</p>')
    if one["kind"] != "demande" or one["assignee"] == PERSON or not (one["steps"] or one["status"] == "ouverte"):
        return ""
    listed = ""
    if one["steps"]:
        share = round(100 * progress.closed(one["steps"]) / len(one["steps"]))
        listed = (f'<div class="head"><h2 class="label">Étapes</h2><span class="small muted">{progress.count(one["steps"])}</span></div>'
                  f'<div class="gauge" aria-hidden="true"><i style="width: {share}%"></i></div>'
                  f'<ul class="steps">{"".join(item(step, roles) for step in one["steps"])}</ul>')
    return f'<section>{listed}{add_form(one, names) if one["status"] == "ouverte" else ""}</section>'


def pass_form(one: dict, names: list[str]) -> str:
    """Confier cette demande ouverte à un autre rôle, avec un mot pour lui."""
    if one["kind"] != "demande" or one["status"] != "ouverte" or one["assignee"] == PERSON:
        return ""
    options = "".join(f'<option value="{esc(name)}">{esc(name)}</option>' for name in names if name != one["assignee"])
    return (f'<details><summary><span class="small muted">Passer à un autre rôle ›</span></summary>'
            f'<form method="post" action="/demande/{one["id"]}/passer" style="display: flex; flex-direction: column; gap: 10px; margin: 0 0 12px">'
            f'<input type="hidden" name="version" value="{one["version"]}">'
            f'<label class="label" for="pass-role">Qui la porte désormais</label><select class="field" id="pass-role" name="role" required '
            f'style="min-height: 44px; font-size: 16px"><option value="">Choisir</option>{options}</select>'
            f'<label class="label" for="pass-text">Un mot pour ce rôle, si besoin</label><textarea class="field" id="pass-text" name="text" rows="2" style="font-size: 16px"></textarea>'
            f'<div class="actions"><button class="btn primary" type="submit" style="min-height: 44px">Passer</button></div></form></details>')


def add_form(one: dict, names: list[str]) -> str:
    options = "".join(f'<option value="{esc(name)}"{" selected" if name == one["assignee"] else ""}>{esc(name)}</option>' for name in names)
    return (f'<details><summary><span class="small muted">Ajouter une étape ›</span></summary>'
            f'<form method="post" action="/demande/{one["id"]}/etape" style="display: flex; flex-direction: column; gap: 10px; margin: 0 0 12px">'
            f'<label class="label" for="step-subject">Ce qu\'il faut faire</label><input class="field" id="step-subject" name="subject" maxlength="120" required style="min-height: 44px; font-size: 16px">'
            f'<label class="label" for="step-role">Qui s\'en charge</label><select class="field" id="step-role" name="role" style="min-height: 44px; font-size: 16px">{options}</select>'
            f'<label class="label" for="step-text">Précisions</label><textarea class="field" id="step-text" name="text" rows="3" style="font-size: 16px"></textarea>'
            f'<div class="actions"><button class="btn primary" type="submit" style="min-height: 44px">Ajouter</button></div></form></details>')
