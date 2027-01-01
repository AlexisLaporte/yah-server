"""Le rendu HTML des pages de gestion (routes/manage.py) : un projet, un rôle, archiver, rouvrir. Mêmes
règles que ui.py : tout est échappé, aucun script ; noms, signes et couleurs : docs/lexique.md."""
import urllib.parse

from . import settings, ui_invite
from .actors import LONG_NAME_MAX
from .changes import who
from .models import model_for
from .names import former
from .projects import COLORS
from .rules import PERSON, TRANSVERSE, key
from .team import since
from .ui import age, author, crumbs, esc, group_label, link, moment, project_link, role_link, shell, tinted, when
from .ui_demands import excerpt, of_role, queued, view
from .ui_tasks import STYLE as MATRIX
from .ui_equipe import CSS as TEAM_CSS
from .ui_equipe import NEVER, STATES, asked_by, columns, join_command, open_links, page_link, resume_command, role_row, said_of, shown_on, startup_said, state_of, tabs
from .ui_prose import plain, prose, untitled

CSS = TEAM_CSS + """
.gesture { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 24px;
  padding: 14px 0; border-top: 1px solid var(--hair); margin: 0; }
.gesture > :first-child { flex: 1 1 260px; min-width: 0; display: flex; flex-direction: column; }
.stack { display: flex; flex-direction: column; gap: 12px; margin: 0; }
.excerpt { margin: 0; white-space: pre-line; overflow-wrap: anywhere; }
.check { display: flex; align-items: center; gap: 12px; min-height: 44px; }
.check input { width: 18px; height: 18px; }
"""
EXCERPT = 320
NOW = 180


def page(title: str, person, body: str, narrow: bool = False) -> str:
    return shell(f"{title} · yah", person, body, "equipe", narrow=narrow, style=CSS + MATRIX)


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'s' if count > 1 else ''}"


def hidden(name: str, value: object) -> str:
    return f'<input type="hidden" name="{name}" value="{esc(value)}">'


def field(name: str, label: str, value: str, hint: str = "", extra: str = "") -> str:
    return (f'<label class="small muted" for="{name}">{esc(label)}</label>'
            f'<input class="field" id="{name}" name="{name}" value="{esc(value)}" autocomplete="off" {extra}>'
            f'{f"<span class=\"small muted\">{esc(hint)}</span>" if hint else ""}')


def options(pairs: list[tuple[str, str]], chosen: str) -> str:
    return "".join(f'<option value="{esc(value)}"{" selected" if value == chosen else ""}>{esc(name)}</option>'
                   for value, name in pairs)


def select(name: str, label: str, inner: str) -> str:
    return (f'<div><label class="small muted" for="{name}">{esc(label)}</label>'
            f'<select class="field" id="{name}" name="{name}" style="min-height: 44px">{inner}</select></div>')


def team_choice(chart, group: str | None, chosen: str, but: str = "", none: str = "Aucune : en tête de son groupe") -> str:
    """Les équipes possibles, celles du projet d'abord ; jamais la sienne propre ni une équipe sous lui."""
    allowed = [row for row in chart.roles.values() if row["leads"] and row["name_key"] != but and not (but and chart.is_under(row["name_key"], but))]
    near = [(row["leads"], f"{row['leads']} · chef : {row['name']}") for row in allowed if row["group_name"] == group]
    far = sorted(((row["leads"], f"{row['leads']} · chef : {row['name']} · {group_label(row['group_name'] or TRANSVERSE)}") for row in allowed
                  if row["group_name"] != group), key=lambda pair: key(pair[0]))
    others = f'<optgroup label="Autres groupes">{options(far, chosen)}</optgroup>' if far else ""
    return options([("", none), *near], chosen) + others


# ---------- Un projet ----------

def in_tree(chart, group: str | None, roles: list[dict]) -> list[tuple[dict, int]]:
    """Les rôles du projet dans l'ordre de l'arbre ; ceux que yah ne connaît que par une session, à la fin."""
    shown = {key(one["role"]): one for one in roles}
    found = [(shown.pop(key(row["name"])), depth) for row, depth in chart.in_order(group) if key(row["name"]) in shown]
    return found + [(one, 0) for one in shown.values()]


def text_block(group: str, kind: str, title: str, row: dict | None) -> str:
    body = (row or {}).get("body") or ""
    shown = (f'<p class="excerpt">{esc(excerpt(plain(body), EXCERPT))}</p><span class="small muted">version {row["version"]} · {esc(when(row["at"]))} · '
             f'{esc(author(row))}</span>' if row else '<p class="muted" style="margin: 0">Pas encore écrit.</p>')
    return (f'<section><div class="line" style="align-items: baseline"><h2 class="label">{title}</h2>'
            f'<a class="small" style="font-weight: 600" href="{esc(link(group, kind))}">{"Lire et modifier" if row else "Écrire"}</a></div>'
            f'{shown}</section>')


def changes_block(found: list[dict]) -> str:
    if not found:
        return ""
    items = "".join(f'<li><span>{esc(one["text"])} <span class="muted">· {esc(one["who"])}, {esc(when(one["at"]))}</span></span></li>'
                    for one in found)
    return f'<section><h2 class="label">Derniers changements</h2><ul class="history">{items}</ul></section>'


TABS = {"taches": "Tâches", "equipe": "Équipe", "but": "But et règles"}
GROUP = """
.views { display: flex; flex-direction: column; } .views > input { position: absolute; opacity: 0; width: 1px; height: 1px; }
.views > nav { display: flex; gap: 22px; border-bottom: 1px solid var(--bd); overflow-x: auto; }
.views > nav label { display: flex; align-items: center; min-height: 48px; border-bottom: 3px solid transparent; color: var(--mute); font-weight: 600; font-size: 15px; white-space: nowrap; cursor: pointer; }
.views > .view { display: none; flex-direction: column; gap: 28px; padding-top: 24px; }
""" + "".join(f"""
#voir-{name}:checked ~ nav label[for=voir-{name}] {{ color: var(--ink); border-bottom-color: var(--primary); }}
#voir-{name}:focus-visible ~ nav label[for=voir-{name}] {{ outline: 2px solid var(--ink); outline-offset: -2px; }}
#voir-{name}:checked ~ .view-{name} {{ display: flex; }}""" for name in TABS) + """
.hue { min-height: 44px; } .hue[aria-pressed=true] { border: 2px solid currentColor; }
.duo { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 28px 48px; }
.adding { display: flex; flex-wrap: wrap; gap: 10px; margin: 0; padding: 10px; border: 1px solid var(--bd); border-radius: 16px; }
.adding > .field { min-height: 44px; font-size: 16px; } .adding > [name=text] { flex: 1 1 260px; border: 0; resize: none; field-sizing: content; } .adding.both { display: grid; } .adding.both > p { margin: 0; } .adding.both > p { padding: 0 6px; }
.picks { display: flex; flex-wrap: wrap; align-items: end; gap: 10px; } .picks label { flex: 1 1 180px; min-width: 0; display: grid; gap: 4px; } .picks select { min-height: 44px; font-size: 16px; width: 100%; }
.adding > select { flex: 0 1 220px; width: auto; min-width: 0; }
"""


def adding(group: str, names: list[str], draft: str, chosen: str, people: list[str], human: str) -> str:
    """Donner une tâche à un agent du groupe : la première ligne en est le titre. `people` : ses personnes, vide tant que personne d'autre
    n'y entre ; elle se donne alors aussi à l'une d'elles, ou à une personne et un agent."""
    if people:
        return adding_for(group, names, draft, chosen, people, human)
    if not names:
        return ""
    return (f'<form class="adding" method="post" action="{esc(project_link(group))}/tache"><textarea class="field" name="text" rows="1" required aria-label="Nouvelle tâche" '
            f'placeholder="Ajouter une tâche">{esc(draft)}</textarea><select class="field" name="role" required aria-label="Qui s\'en charge"><option value="">Pour qui ?</option>'
            f'{options([(name, name) for name in names], chosen)}</select><button class="btn primary" type="submit" style="min-height: 44px">Ajouter</button></form>')


def adding_for(group: str, names: list[str], draft: str, chosen: str, people: list[str], human: str) -> str:
    guests = [name for name in people if name != PERSON]

    def pick(name: str, label: str, nobody: str, found: list[tuple[str, str]], wanted: str) -> str:
        return f'<label class="small">{label}<select class="field" name="{name}"><option value="">{nobody}</option>{options(found, wanted)}</select></label>'
    return (f'<form class="adding both" method="post" action="{esc(project_link(group))}/tache"><textarea class="field" name="text" rows="1" required aria-label="Nouvelle tâche" '
            f'placeholder="Ajouter une tâche">{esc(draft)}</textarea><div class="picks">'
            f'{pick("human", "Une personne", "Aucune", [(name, "Toi, avec un agent" if name == PERSON else name) for name in people], human)}'
            f'{pick("role", "Un agent", "Aucun", [(name, name) for name in names], chosen) if names else ""}'
            '<button class="btn primary" type="submit" style="min-height: 44px">Ajouter</button></div>'
            '<p class="small muted">Une personne, un agent, ou les deux. À deux, l\'agent commence, et seule la personne peut dire que c\'est fini.'
            f'{f" La personne choisie ({esc(", ".join(guests))}) lira cette demande et tout ce qui s\'y écrira ensuite, tes mots compris." if guests else ""}</p></form>')


def painting(group: str, color: str | None) -> str:
    """La couleur du nom : un bouton par couleur, chacun écrit dans la sienne ; un appui suffit."""
    def pick(value: str, said: str) -> str:
        return f'<button class="btn hue" type="submit" name="color" value="{value}" aria-pressed="{"true" if value == (color or "") else "false"}"{tinted(value)}>{said}</button>'
    return (f'<form class="gesture" method="post" action="{esc(project_link(group))}/couleur"><div><b>Couleur du nom</b><span class="small muted">Partout où il sert de titre.</span></div><div class="actions" role="group" aria-label="Couleur du nom">{pick("", "Aucune")}{"".join(pick(one, one.capitalize()) for one in COLORS)}</div></form>')


def one_line(current: str) -> str:
    """« En ce moment » : le début de l'en-cours, sur une ligne."""
    return excerpt(" · ".join(line.strip() for line in plain(current).split("\n") if line.strip()), NOW)


def views(shown: str, bodies: dict[str, str]) -> str:
    """Les trois vues d'un groupe, sans script : toutes sont dans la page, une seule se montre."""
    picks = "".join(f'<input type="radio" name="voir" id="voir-{name}"{" checked" if name == shown else ""}>' for name in bodies)
    names = "".join(f'<label for="voir-{name}">{TABS[name]}</label>' for name in bodies)
    return f'<div class="views">{picks}<nav aria-label="Vues du groupe">{names}</nav>{"".join(f"""<div class="view view-{name}">{body}</div>""" for name, body in bodies.items())}</div>'


def project(person, group: str, row: dict | None, chart, roles: list[dict], texts: dict, changed: list[dict],
            waiting: list[dict], demands: str, note: str, shown: str = "taches", draft: str = "", chosen: str = "", people: list[str] | tuple = (), human: str = "", guests: list[dict] | None = None) -> str:
    """La page d'un groupe actif, ouverte sur ses tâches ; `row` None : les rôles transverses, qui n'en sont pas un. `demands` :
    ses demandes (ui_tasks.of_project) ; `shown` : la vue montrée d'abord ; `draft`, `chosen` : une tâche refusée, à reprendre ; `people`, `human` : adding ;
    `guests` : ses personnes entrées ou invitées (ui_invite.section), ou rien tant qu'on n'invite pas d'ici."""
    title = group_label(group)
    home = row and group
    opened = sum(1 for one in roles if one["open"])
    lead_key = chart.lead_of(group) if row else None
    lead = " · ".join(filter(None, [plural(len(roles), "agent"), f"{plural(opened, 'ouvert')}" if opened else "aucun ouvert",
                                    f"géré par {chart.roles[lead_key]['name']}" if lead_key else ""]))
    asked = asked_by(waiting)
    listed = "".join(role_row(one, asked.get(one["role"], []), depth) for one, depth in in_tree(chart, home, roles))
    crew = (("" if guests is None or not row else ui_invite.section(group, guests)) + f'<section>{columns() if roles else ""}{listed or "<p class=\"muted\">Aucun agent dans ce groupe.</p>"}</section>'
            f'<div class="actions"><a class="btn" href="{esc(project_link(group))}/role">Ajouter un agent</a></div>')
    manage = ""
    if row:
        manage = (f'<section><div class="head"><h2>Gérer le groupe</h2></div>'
                 f'<form class="gesture" style="border-top: 0" method="post" action="{esc(project_link(group))}/dossier">'
                 f'<div>{field("folder", "Dossier de travail", row["folder"] or "", f"Sous {settings.workspace_root()} ; vide : aucun.", "spellcheck=\"false\"")}</div>'
                 f'{hidden("version", row["version"])}<button class="btn" type="submit">Enregistrer</button></form>{painting(group, row["color"])}'
                 f'<div class="gesture"><div><b>Archiver le groupe</b><span class="small muted">Ses agents s\'archivent avec lui : '
                 f'ils ne s\'ouvrent plus et ne reçoivent plus rien. Rien n\'est supprimé.</span></div>'
                 f'<a class="btn danger" href="{esc(project_link(group))}/archiver">Archiver…</a></div></section>')
    aside = (text_block(group, "brief", "But et règles donnés aux agents", texts["brief"]) + text_block(group, "chantier", "En cours", texts["chantier"])
             if row else "") + changes_block(changed)
    doing = one_line((texts.get("chantier") or {}).get("body") or "") if row else ""
    bodies = {"taches": adding(group, [one["role"] for one in roles if one["rank"] is not None], draft, chosen, people, human) + demands, "equipe": crew,
              "but": f'<div class="duo">{aside}</div>{manage}'}
    body = (f'{crumbs(("Groupes", "/equipe"), (title, None))}<div><h1{tinted(row["color"] if row else None)}>{esc(title)}</h1><p class="lead">{esc(lead)}</p>'
            f'{f"<p style=\"margin: 8px 0 0; max-width: 75ch\"><b>En ce moment :</b> {esc(doing)}</p>" if doing else ""}</div>{note}{views(shown, bodies)}')
    return shell(f"{title} · yah", person, body, "equipe", style=CSS + MATRIX + GROUP + (ui_invite.STYLE if guests is not None else ""))


def new_project(person, name: str = "", folder: str = "", note: str = "") -> str:
    body = (f'{crumbs(("Groupes", "/equipe"), ("Nouveau groupe", None))}<div><h1>Nouveau groupe</h1>'
            f'<p class="lead">Tu ajoutes ensuite son brief et ses agents.</p></div>{note}'
            f'<form class="stack" method="post" action="/projets/nouveau">'
            f'{field("name", "Nom", name, "Minuscules, chiffres, « _ » et « - ». Il ne se change plus ensuite.", "required spellcheck=\"false\"")}'
            f'{field("folder", "Dossier de travail (facultatif)", folder, f"Sous {settings.workspace_root()}, par exemple {settings.workspace_root()}mon-projet.", "spellcheck=\"false\"")}'
            f'<div class="actions"><button class="btn primary" type="submit">Créer le groupe</button>'
            f'<a class="btn" href="/equipe">Annuler</a></div></form>')
    return page("Nouveau groupe", person, body, narrow=True)


def where(session: dict) -> str:
    command = join_command(session)
    code = f'<code class="cmd">{esc(command)}</code>' if command else ""
    sign, said = STATES[session["state"]]
    return (f'<li class="gesture"><span><b>{esc(session["role"])}</b><span class="small st-{sign}">{esc(said)}</span></span>'
            f'<span class="small">{esc(session["machine"])}</span>{code}</li>')


def archive_project(person, plan, note: str) -> str:
    name = plan.project["name"]
    head = crumbs(("Groupes", "/equipe"), (name, project_link(name)), ("Archiver", None))
    if plan.is_blocked:
        blocks = ""
        if plan.sessions:
            blocks += (f'<section><h2 class="label">{plural(len(plan.sessions), "session")} encore active{"s" if len(plan.sessions) > 1 else ""}</h2>'
                       f'<p class="small muted" style="margin: 0">Arrête-les sur leur machine, puis reviens ici.</p>'
                       f'<ul class="items">{"".join(map(where, plan.sessions))}</ul></section>')
        if plan.outsiders:
            items = "".join(f'<li class="line"><a href="{esc(role_link(row["name"]))}">{esc(row["name"])}</a>'
                            f'<span class="small muted">{esc(group_label(row["group_name"] or TRANSVERSE))} · {esc(row["team_name"] or row["helps_name"] or "")}</span></li>'
                            for row in plan.outsiders)
            blocks += (f'<section><h2 class="label">Des agents d\'autres groupes sont dans une de ses équipes</h2>'
                       f'<p class="small muted" style="margin: 0">Donne-leur d\'abord une autre équipe, ou retire-les de celle où ils interviennent.</p><ul class="items">{items}</ul></section>')
        body = (f'{head}<h1>« {esc(name)} » ne peut pas encore être archivé</h1>{note}{blocks}<div class="actions">'
                f'<a class="btn" href="{esc(project_link(name))}/archiver">Vérifier à nouveau</a>'
                f'<a class="btn" href="{esc(project_link(name))}">Retour au groupe</a></div>')
        return page(f"Archiver {name}", person, body, narrow=True)
    count = len(plan.roles)
    items = "".join(f'<li class="line"><b>{esc(row["name"])}</b></li>' for row in reversed(plan.roles))
    roles = (f'<section><h2 class="label">{plural(count, "agent")} s\'archive{"nt" if count > 1 else ""} avec lui</h2>'
             f'<p class="small muted" style="margin: 0">Ils ne s\'ouvrent plus et ne reçoivent plus de message. </p><ul class="items">{items}</ul></section>') if count else ""
    demands = view("Demandes ouvertes abandonnées", [queued(one, one["assignee"])
                                                      for one in plan.demands],
                   "Raison notée : « projet archivé ». Leurs auteurs le voient dans leurs nouvelles.") if plan.demands else ""
    label = f"Archiver le groupe et {'ses ' + plural(count, 'agent') if count > 1 else 'son agent'}" if count else "Archiver le groupe"
    body = (f'{head}<div><h1>Archiver « {esc(name)} » ?</h1><p class="lead">Rien n\'est supprimé : textes, fiches et historique '
            f'sont gardés, et tu peux rouvrir le groupe.</p></div>{note}{roles}{demands}'
            f'<form class="actions" style="margin: 0" method="post" action="{esc(project_link(name))}/archiver">{hidden("stamp", plan.stamp)}'
            f'<button class="btn primary" type="submit">{esc(label)}</button>'
            f'<a class="btn" href="{esc(project_link(name))}">Annuler</a></form>')
    return page(f"Archiver {name}", person, body, narrow=True)


def archived_project(person, row: dict, roles: list[dict], note: str) -> str:
    name = row["name"]
    checks = "".join(
        f'<li><label class="check"><input type="checkbox" name="role" value="{esc(one["name"])}"{" checked" if one["is_together"] else ""}>'
        f'<span>{esc(one["name"])} <span class="small muted">· {esc("sous " + one["manager_name"] if one["manager_name"] else "sans manager")}'
        f'{"" if one["is_together"] else " · archivé avant le groupe"}</span></span></label></li>' for one in roles)
    chosen = (f'<fieldset style="border: 0; padding: 0; margin: 0"><legend class="label">Agents à rouvrir avec lui</legend>'
              f'<ul class="items">{checks}</ul></fieldset>') if roles else ""
    body = (f'{crumbs(("Groupes", "/equipe"), ("Archivés", "/archives"), (name, None))}<div><h1>{esc(name)}</h1>'
            f'<p class="lead">Groupe archivé par {esc(who(row))}, {esc(when(row["at"]))}.</p></div>{note}'
            f'<form class="stack" method="post" action="{esc(project_link(name))}/rouvrir">{hidden("version", row["version"])}{chosen}'
            f'<div class="actions"><button class="btn primary" type="submit">Rouvrir le groupe</button>'
            f'<a class="btn" href="/archives">Annuler</a></div></form>')
    return page(name, person, body, narrow=True)


def archives(person, active: int, gone: list[dict], roles: list[dict], note: str) -> str:

    def line(name: str, href: str, said: str) -> str:
        return (f'<div class="gesture"><div><a href="{esc(href)}" style="font-weight: 600">{esc(name)}</a>'
                f'<span class="small muted">{esc(said)}</span></div><a class="btn" href="{esc(href)}">Rouvrir…</a></div>')
    first = "".join(line(row["name"], project_link(row["name"]),
                         f"{plural(row['roles'], 'agent')} · archivé par {who(row)}, {when(row['at'])}") for row in gone)
    second = "".join(line(row["name"], role_link(row["name"]),
                          f"{group_label(row['group_name'] or TRANSVERSE)} · archivé par {who(row)}, {when(row['at'])}") for row in roles)
    body = (f'{note}<div class="actions" style="justify-content: space-between"><div><h1>Archivés</h1>'
            f'<p class="lead">Ce qui ne s\'ouvre plus et ne reçoit plus rien. Tout est gardé.</p></div>'
            f'{tabs("archives", active, len(gone))}</div>'
            f'<section><div class="head"><h2>Groupes</h2></div>{first or "<p class=\"muted\">Aucun groupe archivé.</p>"}</section>'
            f'<section><div class="head"><h2>Agents des groupes actifs</h2></div>{second or "<p class=\"muted\">Aucun.</p>"}</section>')
    return page("Archivés", person, body)


# ---------- Un rôle ----------

def models_page(person, found) -> str:
    """Les modèles de rôle, en entier : une inspiration, reliée à aucune fiche."""
    listed = "".join(f'<section id="{esc(one["name"])}"><h2 class="label">{esc(one["name"])}</h2>'
                     f'{prose(untitled(one["body"]))}</section>' for one in found)
    return page("Modèles de fiche", person, f'{crumbs(("Groupes", "/equipe"), ("Modèles de fiche", None))}<div><h1>Modèles de fiche</h1>'
                f'<p class="lead">Pour s\'inspirer en écrivant une fiche. Les changer ne change aucun agent.</p></div>{listed}', narrow=True)


def new_role(person, group: str, chart, name: str = "", team: str = "", note: str = "", under: str = "") -> str:
    home = None if group == TRANSVERSE else group
    if not name and not team:
        team = next((row["leads"] for row in chart.of_group(home) if row["leads"]), "")
    body = (f'{crumbs(("Groupes", "/equipe"), (group_label(group), project_link(group)), ("Ajouter un agent", None))}'
            f'<div><h1>Ajouter un agent</h1><p class="lead">Des <a href="/modeles">modèles</a> aident à écrire sa fiche.</p></div>{note}<form class="stack" method="post" action="{esc(project_link(group))}/role">'
            f'{field("name", "Nom", name, "Par exemple « jardin cto ». Il ne se change plus ensuite.", "required spellcheck=\"false\"")}'
            f'{f"{hidden('under', under)}<p style=\"margin: 0\">Dans l\'équipe de {esc(under)}.</p>" if under else select("team", "Équipe", team_choice(chart, home, team))}'
            f'<div class="actions"><button class="btn primary" type="submit">Créer l\'agent</button>'
            f'<a class="btn" href="{esc(project_link(group))}">Annuler</a></div></form>')
    return page("Ajouter un agent", person, body, narrow=True)


def crew_block(row: dict, chart) -> str:
    """Les rôles qu'il dirige, et de quoi en placer ou en créer un sous lui : c'est ce qui fait un sous-manager."""
    name, own = row["name"], chart.under.get(row["name_key"], [])
    links = " · ".join(f'<a href="{esc(role_link(one["name"]))}">{esc(one["name"])}</a>' for one in own)
    free = [(one["name"], f"{one['name']} · {'sous ' + one['manager_name'] if one['manager_name'] else 'sans manager'}")
            for one in chart.of_group(row["group_name"])
            if one["name_key"] != row["name_key"] and one["manager_key"] != row["name_key"] and not chart.is_under(row["name_key"], one["name_key"])]
    put = (f'<details><summary><span>Placer un agent sous lui</span><span class="small muted">du même groupe ›</span></summary>'
           f'<form class="stack" method="post" action="{esc(role_link(name))}/equipe">{select("member", "Agent", options(free, ""))}'
           f'<p class="small muted" style="margin: 0">Ses tâches, sa fiche et sa session ne changent pas.</p>'
           f'<div><button class="btn" type="submit">Placer sous « {esc(name)} »</button></div></form></details>') if free else ""
    new = f'{project_link(row["group_name"] or TRANSVERSE)}/role?sous={urllib.parse.quote(name)}'
    if row["leads"]:
        heads = [(one["name"], one["name"]) for one in chart.roles.values() if not one["leads"] and one["name_key"] != row["name_key"]]
        helping = " · ".join(f'<a href="{esc(role_link(one["name"]))}">{esc(one["name"])}</a>' for one in chart.helping.get(row["name_key"], []))
        put += (f'{f"<p class=\"small\" style=\"margin: 0\">Y interviennent : {helping}</p>" if helping else ""}'
                f'<details><summary><span>Renommer l\'équipe, ou lui donner un autre chef</span><span class="small muted">›</span></summary>'
                f'<form class="stack" method="post" action="{esc(role_link(name))}/chef">'
                f'{field("called", "Nom de l\'équipe", row["leads"], "", "required maxlength=\"80\"")}{select("lead", "Chef", options([(name, name), *heads], name))}'
                f'<p class="small muted" style="margin: 0">Avec un autre chef, tous les agents de l\'équipe passent sous lui, « {esc(name)} » compris.</p>'
                f'<div><button class="btn" type="submit">Enregistrer</button></div></form></details>')
    return (f'<section class="stack"><h2 class="label" style="margin: 0">{f"Son équipe : {esc(row['leads'])}" if row["leads"] else "Son équipe"}</h2>'
            f'<p class="{"" if own else "muted"}" style="margin: 0">{links or "Aucun agent sous lui."}</p>{put}'
            f'<a class="small" style="font-weight: 600" href="{esc(new)}">Créer un agent sous lui ›</a></section>')


LOST = "Sa conversation n'est plus sur le disque : l'agent repartira d'une session neuve."


def session_block(found: dict) -> str:
    if found["open"]:
        items = "".join(
            f'<li class="gesture"><div><span class="st-{said_of(one)[0]}">{esc(said_of(one)[1])}</span>'
            f'<span class="small muted">{esc(" · ".join(filter(None, [one["machine"], age(since(one)), shown_on([one])])))}</span></div>'
            f'<span class="actions">{open_links(one)}{f"<code class=\"cmd\">{esc(join_command(one))}</code>" if join_command(one) else ""}</span></li>' for one in found["open"])
        return f'<section><h2 class="label">Session</h2><ul class="items">{items}</ul></section>'
    if startup := found["door"]["startup"]:
        return f'<section><h2 class="label">Session</h2><p style="overflow-wrap: anywhere">{esc(startup_said(startup))}</p></section>'
    opening = f'<div style="margin-bottom: 8px"><a class="btn" href="{esc(page_link(found["role"]))}">Ouvrir…</a></div>' if found["door"]["canOpen"] else ""
    if found["resume"]:
        command = resume_command(found["resume"])
        how = f'<code class="cmd">{esc(command)}</code>' if command else f'<p class="small muted">{LOST}</p>'
        return (f'<section><h2 class="label">Dernière session</h2><p class="small muted">{esc(found["resume"]["machine"])} · fermée '
                f'{esc(moment(found["resume"]["closedAt"]))}</p>{opening}{how}</section>')
    return f'<section><h2 class="label">Session</h2><p class="small muted">{NEVER}</p></section>'


def card_block(row: dict, group: str, card: dict | None) -> str:
    body = (card or {}).get("body") or ""
    shown = (f'<p class="excerpt">{esc(excerpt(plain(body), EXCERPT))}</p><span class="small muted">version {card["version"]} · {esc(when(card["at"]))} · '
             f'{esc(author(card))}</span>' if card else '<p class="muted" style="margin: 0">Pas encore écrite.</p>')
    edit = (f'<a class="small" style="font-weight: 600" href="{esc(link(group, "role", row["name"]))}">'
            f'{"Lire et modifier" if card else "Écrire"}</a>') if row["status"] == "active" else ""
    found = None if card else model_for(row["name"])
    hint = (f'<a class="small" href="/modeles#{esc(found["name"])}">S\'inspirer du modèle « {esc(found["name"])} » ›</a>' if found else "")
    return f'<section><div class="line" style="align-items: baseline"><h2 class="label">Fiche</h2>{edit}</div>{shown}{hint}</section>'


def name_block(row: dict, citing: list[dict]) -> str:
    """Son nom, son nom long, ses anciens noms, et les textes qui en citent encore un. Un rôle archivé ne se renomme pas."""
    name, old = row["name"], former(row)
    was = (f'<p class="small muted" style="margin: 0">Anciens noms, qui mènent toujours ici : {esc(", ".join(old))}.</p>' if old else "")
    texts = "".join(f'<li><a href="{esc(link(one["group"], one["kind"], one["name"]))}">{esc(cited_text(one))}</a></li>' for one in citing)
    left = (f'<div class="small"><p class="muted" style="margin: 0">Ces textes citent encore un ancien nom, à corriger :</p>'
            f'<ul style="margin: 4px 0 0">{texts}</ul></div>' if texts else "")
    form = ""
    if row["status"] == "active":
        form = (f'<details><summary><span>Renommer cet agent</span><span class="small muted">tout le suit ›</span></summary>'
                f'<form class="stack" method="post" action="{esc(role_link(name))}/nom">{hidden("version", row["version"])}'
                f'<label>Nouveau nom<input type="text" name="name" value="{esc(name)}" maxlength="80" required></label>'
                f'<p class="small muted" style="margin: 0">Ses tâches, ses messages, sa fiche et sa session le suivent.</p>'
                f'<div><button class="btn" type="submit">Renommer</button></div></form></details>'
                f'<form class="stack" method="post" action="{esc(role_link(name))}/nom-long"><div>'
                f'{field("long_name", "Nom long", row["long_name"] or "", "Affiché avec son nom. On lui écrit toujours par «\u00a0" + name + "\u00a0». Vide : aucun.", f'maxlength="{LONG_NAME_MAX}"')}</div>'
                f'<div><button class="btn" type="submit">Enregistrer</button></div></form>')
    return f'<section class="stack"><h2 class="label" style="margin: 0">Nom</h2>{form}{was}{left}</section>' if form or was else ""


def cited_text(one: dict) -> str:
    return f"Fiche de {one['name']}" if one["kind"] == "role" else f"{'Brief' if one['kind'] == 'brief' else 'En cours'} de {one['group']}"


def role_tabs(name: str) -> str:
    """Les trois pages d'un agent : les deux premières sont dans site/ (RoleHead.tsx)."""
    said = urllib.parse.quote(name, safe="")
    return (f'<nav class="tabs" aria-label="Pages de {esc(name)}"><a href="/conversation/{said}">Conversation</a><a href="/equipe/{said}">Tâches</a>'
            f'<a href="{esc(role_link(name))}" aria-current="page">Fiche</a></nav>')


def role(person, row: dict, chart, found: dict | None, card: dict | None, mine: dict,
         closed: list[dict], groups: list[str], citing: list[dict], note: str) -> str:
    """La fiche d'un agent et ses réglages ; archivé, avec ce qu'il a fait : il n'a plus d'autre page."""
    name, group = row["name"], row["group_name"] or TRANSVERSE
    is_active = row["status"] == "active"
    if is_active:
        sign, said = STATES[state_of(found)] if found["open"] else STATES["waiting"] if found["door"]["startup"] else ("off", "fermé")
        lead = (f'<span class="dot {sign if sign != "idle" else ""}" aria-hidden="true"></span> '
                f'<span class="st-{sign if sign != "off" else "idle"}">{esc(said)}</span>')
    else:
        lead = f'Archivé par {esc(who(row))}, {esc(when(row["at"]))}. Il ne s\'ouvre plus et ne reçoit plus rien.'
    places = [(one, one) for one in groups]
    if group not in groups and group != TRANSVERSE:
        places = [("", f"{group} (archivé) : choisis un groupe"), *places]
    chosen = group if group in groups or group == TRANSVERSE else ""
    boss = row["team_name"] or "" if row["manager_key"] in chart.roles else ""
    lost = (f'<p class="small muted" style="margin: 0">Son chef, {esc(row["manager_name"])}, est archivé : choisis une équipe.</p>'
            if row["manager_key"] and not boss else "")
    place = (f'<form class="stack" method="post" action="{esc(role_link(name))}"><h2 class="label" style="margin: 0">'
             f'{"Rattachement" if is_active else "Rouvrir"}</h2>{hidden("version", row["version"])}{"" if is_active else hidden("reopen", 1)}'
             f'{select("group", "Groupe", options([*places, (TRANSVERSE, "Aucun (agent transverse)")], chosen))}'
             f'{lost}{select("team", "Équipe", team_choice(chart, row["group_name"], boss, row["name_key"]))}'
             f'{select("helps", "Intervient aussi dans", team_choice(chart, row["group_name"], row["helps_name"] or "", row["name_key"], "Aucune autre équipe"))}'
             f'<div><button class="btn{"" if is_active else " primary"}" type="submit">{"Enregistrer" if is_active else "Rouvrir l\'agent"}</button></div></form>')
    archive = ""
    if is_active:
        under = chart.under.get(row["name_key"], [])
        why = (f"Impossible tant que sa session est active sur {', '.join(sorted({one['machine'] for one in found['open']}))}." if found["open"]
               else f"Impossible tant que des agents sont sous lui : {', '.join(one['name'] for one in under)}." if under else "")
        given = " Ses demandes ouvertes sont abandonnées, et leurs auteurs le voient." if any(map(mine.get, ("news", "now", "later"))) else ""
        gesture = (f'<p class="small muted" style="margin: 0">{esc(why)}</p>' if why else
                   f'<details><summary><span>Archiver cet agent</span><span class="small muted">rien n\'est supprimé ›</span></summary>'
                   f'<form class="stack" method="post" action="{esc(role_link(name))}/archiver">{hidden("version", row["version"])}'
                   f'<p class="small muted" style="margin: 0">Il ne s\'ouvre plus et ne reçoit plus rien.{given}'
                   f' Tu peux le rouvrir.</p>'
                   f'<div><button class="btn danger" type="submit">Archiver « {esc(name)} »</button></div></form></details>')
        archive = f'<section><h2 class="label">Archiver</h2>{gesture}</section>'
    led = len(chart.under.get(row["name_key"], []))
    rank = "".join([f' · sous <a href="{esc(role_link(boss))}">{esc(boss)}</a>' if boss else "",
                    f" · dirige {plural(led, 'agent')}" if led else ""]) if is_active else ""
    long_name = f'<p style="margin: 0; overflow-wrap: anywhere">{esc(row["long_name"])}</p>' if row["long_name"] else ""
    main = card_block(row, group, card) + (session_block(found) + crew_block(row, chart) if is_active else of_role(row["name"], mine, closed))
    body = (f'{crumbs(("Groupes", "/equipe"), (group_label(group), project_link(group)), (name, None))}<div><h1>{esc(name)}</h1>{long_name}'
            f'<p class="lead">{lead}{rank}</p></div>{role_tabs(name) if is_active else ""}{note}'
            f'<div class="split"><div class="main stack" style="gap: 28px">{main}</div>'
            f'<aside class="stack" style="gap: 28px; flex-basis: 300px">{place}{name_block(row, citing)}{archive}</aside></div>')
    return page(name, person, body)
