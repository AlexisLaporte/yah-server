"""Le rendu HTML des pages de gestion (routes/manage.py) : un projet, un rôle, archiver, rouvrir. Mêmes
règles que ui.py : tout est échappé, aucun script ; noms, signes et couleurs : docs/lexique.md."""
import urllib.parse

from . import settings
from .changes import who
from .models import model_for
from .names import former
from .rules import TRANSVERSE, key
from .team import since
from .ui import age, author, crumbs, esc, group_label, link, moment, number, project_link, role_link, shell, when
from .ui_demands import excerpt, of_role, queued, rest_said, view
from .ui_tasks import STYLE as MATRIX
from .ui_equipe import CSS as TEAM_CSS
from .ui_equipe import NEVER, STATES, asked_by, columns, join_command, open_links, resume_command, role_row, said_of, shown_on, state_of, tabs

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


def managers(chart, group: str | None, chosen: str, but: str = "") -> str:
    """Les managers possibles : les rôles du projet d'abord ; jamais le rôle lui-même ni un rôle sous lui."""
    allowed = [row for row in chart.roles.values() if row["name_key"] != but and not (but and chart.is_above(but, row["name_key"]))]
    near = [(row["name"], row["name"]) for row in allowed if row["group_name"] == group]
    far = sorted(((row["name"], f"{row['name']} · {group_label(row['group_name'] or TRANSVERSE)}") for row in allowed
                  if row["group_name"] != group), key=lambda pair: key(pair[0]))
    others = f'<optgroup label="Autres projets">{options(far, chosen)}</optgroup>' if far else ""
    return options([("", "Sans manager"), *near], chosen) + others


# ---------- Un projet ----------

def in_tree(chart, group: str | None, roles: list[dict]) -> list[tuple[dict, int]]:
    """Les rôles du projet dans l'ordre de l'arbre ; ceux que yah ne connaît que par une session, à la fin."""
    shown = {key(one["role"]): one for one in roles}
    found = [(shown.pop(key(row["name"])), depth) for row, depth in chart.in_order(group) if key(row["name"]) in shown]
    return found + [(one, 0) for one in shown.values()]


def text_block(group: str, kind: str, title: str, row: dict | None) -> str:
    body = (row or {}).get("body") or ""
    shown = (f'<p class="excerpt">{esc(excerpt(body, EXCERPT))}</p><span class="small muted">version {row["version"]} · {esc(when(row["at"]))} · '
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


def project(person, group: str, row: dict | None, chart, roles: list[dict], texts: dict, changed: list[dict],
            waiting: list[dict], demands: str, note: str) -> str:
    """La page d'un projet actif ; `row` None : les rôles transverses, qui ne sont pas un projet. `demands` :
    ses demandes (ui_tasks.of_project)."""
    title = group_label(group)
    home = row and group
    opened = sum(1 for one in roles if one["open"])
    lead_key = chart.lead_of(group) if row else None
    lead = " · ".join(filter(None, [plural(len(roles), "rôle"), f"{plural(opened, 'ouvert')}" if opened else "aucun ouvert",
                                    f"géré par {chart.roles[lead_key]['name']}" if lead_key else ""]))
    asked = asked_by(waiting)
    listed = "".join(role_row(one, asked.get(one["role"], []), depth) for one, depth in in_tree(chart, home, roles))
    main = (f'<section><div class="head"><h2>Rôles</h2></div>{columns() if roles else ""}'
            f'{listed or "<p class=\"muted\">Aucun rôle.</p>"}</section>{demands}')
    manage = ""
    if row:
        manage = (f'<section><div class="head"><h2>Gérer le projet</h2></div>'
                 f'<form class="gesture" style="border-top: 0" method="post" action="{esc(project_link(group))}/dossier">'
                 f'<div>{field("folder", "Dossier de travail", row["folder"] or "", f"Sous {settings.workspace_root()} ; vide : aucun.", "spellcheck=\"false\"")}</div>'
                 f'{hidden("version", row["version"])}<button class="btn" type="submit">Enregistrer</button></form>'
                 f'<div class="gesture"><div><b>Archiver le projet</b><span class="small muted">Ses rôles s\'archivent avec lui : '
                 f'ils ne s\'ouvrent plus et ne reçoivent plus rien. Rien n\'est supprimé.</span></div>'
                 f'<a class="btn danger" href="{esc(project_link(group))}/archiver">Archiver…</a></div></section>')
    aside = (text_block(group, "brief", "Brief", texts["brief"]) + text_block(group, "chantier", "En cours", texts["chantier"])
             if row else "") + changes_block(changed)
    body = (f'{crumbs(("Équipe", "/equipe"), (title, None))}'
            f'<div class="actions" style="justify-content: space-between; align-items: flex-end"><div><h1>{esc(title)}</h1>'
            f'<p class="lead">{esc(lead)} · <a href="#demandes">voir les demandes ›</a></p></div><a class="btn" href="{esc(project_link(group))}/role">Ajouter un rôle</a></div>'
            f'{note}{main}<div class="duo">{aside}</div>{manage}')
    return page(title, person, body)


def new_project(person, name: str = "", folder: str = "", note: str = "") -> str:
    body = (f'{crumbs(("Équipe", "/equipe"), ("Nouveau projet", None))}<div><h1>Nouveau projet</h1>'
            f'<p class="lead">Tu ajoutes ensuite son brief et ses rôles.</p></div>{note}'
            f'<form class="stack" method="post" action="/projets/nouveau">'
            f'{field("name", "Nom", name, "Minuscules, chiffres, « _ » et « - ». Il ne se change plus ensuite.", "required spellcheck=\"false\"")}'
            f'{field("folder", "Dossier de travail (facultatif)", folder, f"Sous {settings.workspace_root()}, par exemple {settings.workspace_root()}mon-projet.", "spellcheck=\"false\"")}'
            f'<div class="actions"><button class="btn primary" type="submit">Créer le projet</button>'
            f'<a class="btn" href="/equipe">Annuler</a></div></form>')
    return page("Nouveau projet", person, body, narrow=True)


def where(session: dict) -> str:
    command = join_command(session)
    code = f'<code class="cmd">{esc(command)}</code>' if command else ""
    sign, said = STATES[session["state"]]
    return (f'<li class="gesture"><span><b>{esc(session["role"])}</b><span class="small st-{sign}">{esc(said)}</span></span>'
            f'<span class="small">{esc(session["machine"])}</span>{code}</li>')


def archive_project(person, plan, note: str) -> str:
    name = plan.project["name"]
    head = crumbs(("Équipe", "/equipe"), (name, project_link(name)), ("Archiver", None))
    if plan.is_blocked:
        blocks = ""
        if plan.sessions:
            blocks += (f'<section><h2 class="label">{plural(len(plan.sessions), "session")} encore active{"s" if len(plan.sessions) > 1 else ""}</h2>'
                       f'<p class="small muted" style="margin: 0">Arrête-les sur leur machine, puis reviens ici.</p>'
                       f'<ul class="items">{"".join(map(where, plan.sessions))}</ul></section>')
        if plan.outsiders:
            items = "".join(f'<li class="line"><a href="{esc(role_link(row["name"]))}">{esc(row["name"])}</a>'
                            f'<span class="small muted">{esc(group_label(row["group_name"] or TRANSVERSE))} · sous {esc(row["manager_name"])}</span></li>'
                            for row in plan.outsiders)
            blocks += (f'<section><h2 class="label">Des rôles d\'autres projets sont sous un des siens</h2>'
                       f'<p class="small muted" style="margin: 0">Donne-leur d\'abord un autre manager.</p><ul class="items">{items}</ul></section>')
        body = (f'{head}<h1>« {esc(name)} » ne peut pas encore être archivé</h1>{note}{blocks}<div class="actions">'
                f'<a class="btn" href="{esc(project_link(name))}/archiver">Vérifier à nouveau</a>'
                f'<a class="btn" href="{esc(project_link(name))}">Retour au projet</a></div>')
        return page(f"Archiver {name}", person, body, narrow=True)
    count = len(plan.roles)
    items = "".join(f'<li class="line"><b>{esc(row["name"])}</b></li>' for row in reversed(plan.roles))
    roles = (f'<section><h2 class="label">{plural(count, "rôle")} s\'archive{"nt" if count > 1 else ""} avec lui</h2>'
             f'<p class="small muted" style="margin: 0">Ils ne s\'ouvrent plus et ne reçoivent plus de message. </p><ul class="items">{items}</ul></section>') if count else ""
    demands = view("Demandes ouvertes abandonnées", [queued(one, one["assignee"])
                                                      for one in plan.demands],
                   "Raison notée : « projet archivé ». Leurs auteurs le voient dans leurs nouvelles.") if plan.demands else ""
    label = f"Archiver le projet et {'ses ' + plural(count, 'rôle') if count > 1 else 'son rôle'}" if count else "Archiver le projet"
    body = (f'{head}<div><h1>Archiver « {esc(name)} » ?</h1><p class="lead">Rien n\'est supprimé : textes, fiches et historique '
            f'sont gardés, et tu peux rouvrir le projet.</p></div>{note}{roles}{demands}'
            f'<form class="actions" style="margin: 0" method="post" action="{esc(project_link(name))}/archiver">{hidden("stamp", plan.stamp)}'
            f'<button class="btn primary" type="submit">{esc(label)}</button>'
            f'<a class="btn" href="{esc(project_link(name))}">Annuler</a></form>')
    return page(f"Archiver {name}", person, body, narrow=True)


def archived_project(person, row: dict, roles: list[dict], note: str) -> str:
    name = row["name"]
    checks = "".join(
        f'<li><label class="check"><input type="checkbox" name="role" value="{esc(one["name"])}"{" checked" if one["is_together"] else ""}>'
        f'<span>{esc(one["name"])} <span class="small muted">· {esc("sous " + one["manager_name"] if one["manager_name"] else "sans manager")}'
        f'{"" if one["is_together"] else " · archivé avant le projet"}</span></span></label></li>' for one in roles)
    chosen = (f'<fieldset style="border: 0; padding: 0; margin: 0"><legend class="label">Rôles à rouvrir avec lui</legend>'
              f'<ul class="items">{checks}</ul></fieldset>') if roles else ""
    body = (f'{crumbs(("Équipe", "/equipe"), ("Archivés", "/archives"), (name, None))}<div><h1>{esc(name)}</h1>'
            f'<p class="lead">Projet archivé par {esc(who(row))}, {esc(when(row["at"]))}.</p></div>{note}'
            f'<form class="stack" method="post" action="{esc(project_link(name))}/rouvrir">{hidden("version", row["version"])}{chosen}'
            f'<div class="actions"><button class="btn primary" type="submit">Rouvrir le projet</button>'
            f'<a class="btn" href="/archives">Annuler</a></div></form>')
    return page(name, person, body, narrow=True)


def archives(person, projects: list[dict], roles: list[dict], note: str) -> str:
    gone = [row for row in projects if row["status"] == "archived"]

    def line(name: str, href: str, said: str) -> str:
        return (f'<div class="gesture"><div><a href="{esc(href)}" style="font-weight: 600">{esc(name)}</a>'
                f'<span class="small muted">{esc(said)}</span></div><a class="btn" href="{esc(href)}">Rouvrir…</a></div>')
    first = "".join(line(row["name"], project_link(row["name"]),
                         f"{plural(row['roles'], 'rôle')} · archivé par {who(row)}, {when(row['at'])}") for row in gone)
    second = "".join(line(row["name"], role_link(row["name"]),
                          f"{group_label(row['group_name'] or TRANSVERSE)} · archivé par {who(row)}, {when(row['at'])}") for row in roles)
    body = (f'{note}<div class="actions" style="justify-content: space-between"><div><h1>Archivés</h1>'
            f'<p class="lead">Ce qui ne s\'ouvre plus et ne reçoit plus rien. Tout est gardé.</p></div>'
            f'{tabs("archives", len(projects) - len(gone), len(gone))}</div>'
            f'<section><div class="head"><h2>Projets</h2></div>{first or "<p class=\"muted\">Aucun projet archivé.</p>"}</section>'
            f'<section><div class="head"><h2>Rôles des projets actifs</h2></div>{second or "<p class=\"muted\">Aucun.</p>"}</section>')
    return page("Archivés", person, body)


# ---------- Un rôle ----------

def models_page(person, found) -> str:
    """Les modèles de rôle, en entier : une inspiration, reliée à aucune fiche."""
    listed = "".join(f'<section id="{esc(one["name"])}"><h2 class="label">{esc(one["name"])}</h2>'
                     f'<p class="excerpt">{esc(one["body"].split(chr(10), 1)[-1].strip())}</p></section>' for one in found)
    return page("Modèles de rôle", person, f'{crumbs(("Équipe", "/equipe"), ("Modèles de rôle", None))}<div><h1>Modèles de rôle</h1>'
                f'<p class="lead">Pour s\'inspirer en écrivant une fiche. Les changer ne change aucun rôle.</p></div>{listed}', narrow=True)


def new_role(person, group: str, chart, name: str = "", manager: str = "", note: str = "") -> str:
    home = None if group == TRANSVERSE else group
    if not name and not manager:
        manager = next((row["name"] for row in chart.of_group(home) if chart.manages(row["name_key"])), "")
    body = (f'{crumbs(("Équipe", "/equipe"), (group_label(group), project_link(group)), ("Ajouter un rôle", None))}'
            f'<div><h1>Ajouter un rôle</h1><p class="lead">Des <a href="/modeles">modèles</a> aident à écrire sa fiche.</p></div>{note}<form class="stack" method="post" action="{esc(project_link(group))}/role">'
            f'{field("name", "Nom", name, "Par exemple « jardin cto ». Il ne se change plus ensuite.", "required spellcheck=\"false\"")}'
            f'{select("manager", "Manager", managers(chart, home, manager))}'
            f'<div class="actions"><button class="btn primary" type="submit">Créer le rôle</button>'
            f'<a class="btn" href="{esc(project_link(group))}">Annuler</a></div></form>')
    return page("Ajouter un rôle", person, body, narrow=True)


def crew_block(row: dict, chart) -> str:
    """Les rôles qu'il dirige, et de quoi en placer ou en créer un sous lui : c'est ce qui fait un sous-manager."""
    name, own = row["name"], chart.under.get(row["name_key"], [])
    links = " · ".join(f'<a href="{esc(role_link(one["name"]))}">{esc(one["name"])}</a>' for one in own)
    free = [(one["name"], f"{one['name']} · {'sous ' + one['manager_name'] if one['manager_name'] else 'sans manager'}")
            for one in chart.of_group(row["group_name"])
            if one["name_key"] != row["name_key"] and one["manager_key"] != row["name_key"] and not chart.is_above(one["name_key"], row["name_key"])]
    put = (f'<details><summary><span>Placer un rôle sous lui</span><span class="small muted">du même projet ›</span></summary>'
           f'<form class="stack" method="post" action="{esc(role_link(name))}/equipe">{select("member", "Rôle", options(free, ""))}'
           f'<p class="small muted" style="margin: 0">Ses tâches, sa fiche et sa session ne changent pas.</p>'
           f'<div><button class="btn" type="submit">Placer sous « {esc(name)} »</button></div></form></details>') if free else ""
    new = f'{project_link(row["group_name"] or TRANSVERSE)}/role?manager={urllib.parse.quote(name)}'
    return (f'<section class="stack"><h2 class="label" style="margin: 0">Son équipe</h2>'
            f'<p class="{"" if own else "muted"}" style="margin: 0">{links or "Aucun rôle sous lui."}</p>{put}'
            f'<a class="small" style="font-weight: 600" href="{esc(new)}">Créer un rôle sous lui ›</a></section>')


LOST = "Sa conversation n'est plus sur le disque : le rôle repartira d'une session neuve."


def session_block(found: dict) -> str:
    if found["open"]:
        items = "".join(
            f'<li class="gesture"><div><span class="st-{said_of(one)[0]}">{esc(said_of(one)[1])}</span>'
            f'<span class="small muted">{esc(" · ".join(filter(None, [one["machine"], age(since(one)), shown_on([one])])))}</span></div>'
            f'<span class="actions">{open_links(one)}{f"<code class=\"cmd\">{esc(join_command(one))}</code>" if join_command(one) else ""}</span></li>' for one in found["open"])
        return f'<section><h2 class="label">Session</h2><ul class="items">{items}</ul></section>'
    if found["resume"]:
        command = resume_command(found["resume"])
        how = f'<code class="cmd">{esc(command)}</code>' if command else f'<p class="small muted">{LOST}</p>'
        return (f'<section><h2 class="label">Dernière session</h2><p class="small muted">{esc(found["resume"]["machine"])} · fermée '
                f'{esc(moment(found["resume"]["closedAt"]))}</p>{how}</section>')
    return f'<section><h2 class="label">Session</h2><p class="small muted">{NEVER}</p></section>'


def write_block(person, name: str, mine: dict, about: str = "", draft: str = "") -> str:
    """Écrire au rôle : sur une de ses tâches ouvertes, ou pour lui en donner une nouvelle."""
    listed = [(str(one["id"]), f"{number(one)} · {excerpt(one['subject'], 70)}") for one in open_tasks(mine)]
    which = select("about", "À propos de", options([("", "Une nouvelle tâche"), *listed], about))
    return (f'<section><h2 class="label">Écrire à {esc(name)}</h2>'
            f'<form class="stack" method="post" action="{esc(role_link(name))}/message">{which}'
            f'<textarea class="field" name="text" rows="4" required aria-label="Message" style="font-size: 15px">\n{esc(draft)}</textarea>'
            f'<div class="actions"><button class="btn primary" type="submit">Envoyer</button>'
            f'<span class="small muted">Signé {esc(person.name)} (page). Sa réponse arrive dans ta boîte.</span></div></form></section>')


def open_tasks(mine: dict) -> list[dict]:
    """Ce qu'un rôle porte et n'a pas fini, dans l'ordre de ses files."""
    found = {one["id"]: one for place in ("now", "later", "news") for one in mine[place]}
    return [one for one in found.values() if one["kind"] == "demande" and one["status"] == "ouverte" and key(one["assignee"]) == key(mine["role"])]


def card_block(row: dict, group: str, card: dict | None) -> str:
    body = (card or {}).get("body") or ""
    shown = (f'<p class="excerpt">{esc(excerpt(body, EXCERPT))}</p><span class="small muted">version {card["version"]} · {esc(when(card["at"]))} · '
             f'{esc(author(card))}</span>' if card else '<p class="muted" style="margin: 0">Pas encore écrite.</p>')
    edit = (f'<a class="small" style="font-weight: 600" href="{esc(link(group, "role", row["name"]))}">'
            f'{"Lire et modifier" if card else "Écrire"}</a>') if row["status"] == "active" else ""
    found = None if card else model_for(row["name"])
    hint = (f'<a class="small" href="/modeles#{esc(found["name"])}">S\'inspirer du modèle « {esc(found["name"])} » ›</a>' if found else "")
    return f'<section><div class="line" style="align-items: baseline"><h2 class="label">Fiche</h2>{edit}</div>{shown}{hint}</section>'


def name_block(row: dict, citing: list[dict]) -> str:
    """Son nom, ses anciens noms, et les textes qui en citent encore un. Un rôle archivé ne se renomme pas."""
    name, old = row["name"], former(row)
    was = (f'<p class="small muted" style="margin: 0">Anciens noms, qui mènent toujours ici : {esc(", ".join(old))}.</p>' if old else "")
    texts = "".join(f'<li><a href="{esc(link(one["group"], one["kind"], one["name"]))}">{esc(cited_text(one))}</a></li>' for one in citing)
    left = (f'<div class="small"><p class="muted" style="margin: 0">Ces textes citent encore un ancien nom, à corriger :</p>'
            f'<ul style="margin: 4px 0 0">{texts}</ul></div>' if texts else "")
    form = ""
    if row["status"] == "active":
        form = (f'<details><summary><span>Renommer ce rôle</span><span class="small muted">tout le suit ›</span></summary>'
                f'<form class="stack" method="post" action="{esc(role_link(name))}/nom">{hidden("version", row["version"])}'
                f'<label>Nouveau nom<input type="text" name="name" value="{esc(name)}" maxlength="80" required></label>'
                f'<p class="small muted" style="margin: 0">Ses tâches, ses messages, sa fiche et sa session le suivent.</p>'
                f'<div><button class="btn" type="submit">Renommer</button></div></form></details>')
    return f'<section class="stack"><h2 class="label" style="margin: 0">Nom</h2>{form}{was}{left}</section>' if form or was else ""


def cited_text(one: dict) -> str:
    return f"Fiche de {one['name']}" if one["kind"] == "role" else f"{'Brief' if one['kind'] == 'brief' else 'En cours'} de {one['group']}"


def role(person, row: dict, chart, found: dict | None, card: dict | None, mine: dict,
         closed: list[dict], groups: list[str], citing: list[dict], note: str, about: str = "", draft: str = "") -> str:
    name, group = row["name"], row["group_name"] or TRANSVERSE
    is_active = row["status"] == "active"
    if is_active:
        sign, said = STATES[state_of(found)] if found["open"] else ("off", "fermé")
        lead = (f'<span class="dot {sign if sign != "idle" else ""}" aria-hidden="true"></span> '
                f'<span class="st-{sign if sign != "off" else "idle"}">{esc(said)}</span>')
    else:
        lead = f'Archivé par {esc(who(row))}, {esc(when(row["at"]))}. Il ne s\'ouvre plus et ne reçoit plus rien.'
    places = [(one, one) for one in groups]
    if group not in groups and group != TRANSVERSE:
        places = [("", f"{group} (archivé) : choisis un projet"), *places]
    chosen = group if group in groups or group == TRANSVERSE else ""
    boss = row["manager_name"] if row["manager_key"] in chart.roles else ""
    lost = (f'<p class="small muted" style="margin: 0">Son manager, {esc(row["manager_name"])}, est archivé : choisis-en un autre.</p>'
            if row["manager_key"] and not boss else "")
    place = (f'<form class="stack" method="post" action="{esc(role_link(name))}"><h2 class="label" style="margin: 0">'
             f'{"Rattachement" if is_active else "Rouvrir"}</h2>{hidden("version", row["version"])}{"" if is_active else hidden("reopen", 1)}'
             f'{select("group", "Projet", options([*places, (TRANSVERSE, "Aucun (rôle transverse)")], chosen))}'
             f'{lost}{select("manager", "Manager", managers(chart, row["group_name"], boss, row["name_key"]))}'
             f'<div><button class="btn{"" if is_active else " primary"}" type="submit">{"Enregistrer" if is_active else "Rouvrir le rôle"}</button></div></form>')
    archive = ""
    if is_active:
        under = chart.under.get(row["name_key"], [])
        why = (f"Impossible tant que sa session est active sur {', '.join(sorted({one['machine'] for one in found['open']}))}." if found["open"]
               else f"Impossible tant que des rôles sont sous lui : {', '.join(one['name'] for one in under)}." if under else "")
        given = " Ses demandes ouvertes sont abandonnées, et leurs auteurs le voient." if any(map(mine.get, ("news", "now", "later"))) else ""
        gesture = (f'<p class="small muted" style="margin: 0">{esc(why)}</p>' if why else
                   f'<details><summary><span>Archiver ce rôle</span><span class="small muted">rien n\'est supprimé ›</span></summary>'
                   f'<form class="stack" method="post" action="{esc(role_link(name))}/archiver">{hidden("version", row["version"])}'
                   f'<p class="small muted" style="margin: 0">Il ne s\'ouvre plus et ne reçoit plus rien.{given}'
                   f' Tu peux le rouvrir.</p>'
                   f'<div><button class="btn danger" type="submit">Archiver « {esc(name)} »</button></div></form></details>')
        archive = f'<section><h2 class="label">Archiver</h2>{gesture}</section>'
    led = len(chart.under.get(row["name_key"], []))
    rank = "".join([f' · sous <a href="{esc(role_link(boss))}">{esc(boss)}</a>' if boss else "",
                    f" · dirige {plural(led, 'rôle')}" if led else ""]) if is_active else ""
    main = ((session_block(found) + write_block(person, name, {**mine, "role": name}, about, draft) if is_active else "")
            + of_role(row["name"], mine, closed, rest_said(found) if found else ""))
    body = (f'{crumbs(("Équipe", "/equipe"), (group_label(group), project_link(group)), (name, None))}<div><h1>{esc(name)}</h1>'
            f'<p class="lead">{lead}{rank}</p></div>{note}'
            f'<div class="split"><div class="main stack" style="gap: 28px">{main}</div>'
            f'<aside class="stack" style="gap: 28px; flex-basis: 300px">{card_block(row, group, card)}{crew_block(row, chart) if is_active else ""}{place}{name_block(row, citing)}{archive}</aside></div>')
    return page(name, person, body)
