"""Le rendu HTML de l'équipe (routes/equipe.py), d'après GET /team : mêmes règles que ui.py, tout
est échappé, aucun script. Noms, signes, couleurs et ordre : lexique du README (/team rend déjà
groupes et rôles dans l'ordre d'affichage)."""
import shlex

from .routes.sessions import UNKNOWN_RENDER
from .team import activity, role_state, since
from .threads import is_asked
from .ui import age, ago, esc, group_label, moment, number, project_link, role_link, shell
from .ui_boite import first_asked, kind_of, sign_of
from .ui_demands import heat, of_person, stalled_said

# L'état d'une session : (classe du signe, nom montré). « attend ta réponse » couvre question et reply.
STATES = {"working": ("run", "au travail"), "waiting": ("wait", "attend ta réponse"), "idle": ("idle", "au repos")}
WAITING_FIRST = ("waiting", "working", "idle")
# yah ne garde que deux jours une session fermée : au-delà, il ne sait pas si le rôle a déjà tourné.
NEVER = "aucune session depuis deux jours"

CSS = """
.stats { display: flex; gap: 32px; margin: 0; flex-wrap: wrap; }
.stats dt { font-size: 12px; color: var(--mute); } .stats dd { margin: 0; font-size: 24px; font-weight: 700; letter-spacing: -.02em; }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
.tile { display: flex; flex-direction: column; gap: 6px; padding: 14px 16px; border: 1px solid var(--bd); border-radius: 8px; color: var(--ink); }
.tile:hover { background: var(--card); text-decoration: none; }
.tile .kind { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 600; }
.role { display: grid; grid-template-columns: minmax(170px, 210px) 120px 76px 132px minmax(0, 1fr) minmax(0, 230px);
  grid-template-areas: "who state where last for cmd"; gap: 16px; align-items: center; min-height: 52px; padding: 6px 8px;
  border-top: 1px solid var(--hair); border-radius: 6px; }
.role:hover { background: var(--card); }
.role.cols { font-size: 12px; color: var(--mute); min-height: 0; border-top: 0; } .role.cols:hover { background: none; }
.role.closed { opacity: .62; }
.c-who { grid-area: who; display: flex; align-items: center; gap: 10px; min-width: 0; }
.c-state { grid-area: state; font-size: 13px; font-weight: 600; } .c-where { grid-area: where; font-size: 13px; }
.c-last { grid-area: last; font-size: 13px; color: var(--mute); } .c-for { grid-area: for; font-size: 13px; min-width: 0; display: flex; flex-direction: column; }
.counts { font-size: 12px; color: var(--mute); }
.doing { color: var(--mute); margin-left: -13px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.c-cmd { grid-area: cmd; min-width: 0; }
.see { display: flex; gap: 14px; font-size: 13px; font-weight: 600; margin-bottom: 4px; } .see:last-child { margin: 0; }
.avatar { position: relative; flex: none; width: 32px; height: 32px; border-radius: 999px; background: var(--card);
  font-size: 11px; font-weight: 700; letter-spacing: .02em; display: flex; align-items: center; justify-content: center; }
.avatar .dot { position: absolute; right: -1px; bottom: -1px; width: 10px; height: 10px; border: 2px solid var(--desk); }
.avatar .dot.off { border-color: var(--desk); background: var(--hair); }
.name { display: flex; flex-direction: column; min-width: 0; } .name b { font-weight: 600; }
.name span { font-size: 12px; color: var(--mute); }
.cmd { display: block; padding: 5px 10px; border-radius: 6px; background: var(--card); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cmd-label { display: none; font-size: 12px; color: var(--mute); }
.tabs { display: flex; gap: 4px; flex-wrap: wrap; } .tabs a { display: inline-flex; align-items: center; min-height: 40px; padding: 0 16px;
  border-radius: 999px; color: var(--mute); } .tabs a[aria-current] { background: var(--card); color: var(--ink); font-weight: 600; }
.proj { display: grid; grid-template-columns: minmax(160px, 1.2fr) 1fr 1.4fr 1fr; gap: 4px 16px; align-items: center; min-height: 52px;
  padding: 8px; border-top: 1px solid var(--hair); }
.proj.cols { min-height: 0; border-top: 0; font-size: 12px; color: var(--mute); }
.proj .press { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; min-width: 0; }
.folded > summary { color: var(--mute); font-size: 13px; padding: 0 8px; border-top: 1px solid var(--hair); justify-content: flex-start; }
.duo { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 32px 40px; }
@media (max-width: 900px) {
  .role { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "who where" "state state" "for for" "cmd cmd";
    gap: 4px 12px; padding: 12px 0; border-radius: 0; }
  .role:hover { background: none; } .role.cols { display: none; }
  .c-state, .c-for, .c-cmd { padding-left: 42px; } .c-last { display: none; } .c-where { color: var(--mute); }
  .proj { grid-template-columns: minmax(0, 1fr) auto; padding: 12px 0; } .proj.cols { display: none; } .proj .press { grid-column: 1 / -1; order: 3; }
  .c-state .when { font-weight: 400; color: var(--mute); } .cmd-label { display: block; }
  .see ~ .cmd, .see ~ .cmd-label { display: none; } }
@media (min-width: 901px) { .c-state .when { display: none; } }
"""


def initials(name: str) -> str:
    return "".join(part[0] for part in name.split()[:2]).upper() or "?"


def join_command(session: dict) -> str:
    terminal = session.get("terminal") or {}
    if terminal.get("kind") == "tmux":
        return f"tmux attach -t {shlex.quote(terminal['session'])}"
    if terminal.get("kind") == "kitty":
        return f"kitty @ --to {shlex.quote(terminal['listen'])} focus-window --match id:{terminal['window']}"
    return ""


def resume_command(resume: dict) -> str:
    command = f"claude --resume {resume['sid']}"
    return f"cd {shlex.quote(resume['cwd'])} && {command}" if resume.get("cwd") else command


def said_of(session: dict) -> tuple[str, str]:
    return STATES[activity(session)]


def state_of(role: dict) -> str:
    return role_state(role) or "idle"


def open_links(session: dict) -> str:
    """Voir la session : dans Claude, où l'on peut lui répondre, et la copie de son écran."""
    links = []
    if session.get("link"):
        links.append(f'<a href="{esc(session["link"])}" target="_blank" rel="noopener">Ouvrir ›</a>')
    if session.get("terminal"):
        links.append(f'<a href="/ecran/{esc(session["sid"])}">Écran ›</a>')
    return f'<span class="see">{"".join(links)}</span>' if links else ""


def counted(role: dict) -> str:
    """Ses demandes en comptes : ce qui n'est pas rangé, ses deux files, et ce qu'il attend."""
    counts = role["counts"]
    words = (("news", "nouvelle"), ("now", "maintenant"), ("later", "plus tard"), ("waiting", "attendue"))
    return " · ".join(f"{counts[place]} {word}{'s' if place in ('news', 'waiting') and counts[place] > 1 else ''}"
                      for place, word in words if counts[place])


def current(role: dict) -> str:
    """Sa demande en cours : l'étoile de la personne, son urgence en couleur, et depuis quand elle est à l'arrêt."""
    one, halted = role["now"], stalled_said(role["stalledSince"])
    if one is None:
        return ""
    return (f'<span class="doing demand {heat(one)}">{"★ " if one["starred"] else ""}{number(one)} {esc(one["subject"])}</span>'
            f'{f"<span class=\"small\">{halted}</span>" if halted else ""}')


def for_person(asked: list[dict]) -> str:
    """Les demandes d'un rôle à la personne : la plus pressante s'ouvre d'un geste."""
    if not asked:
        return ""
    first = max(asked, key=lambda one: one["blocking"])
    word = "blocage" if all(one["blocking"] for one in asked) else "demande"
    words = f"{len(asked)} {word}{'s' if len(asked) > 1 else ''}"
    return f'<a href="/boite/{first["id"]}" style="font-weight: 600">{esc(words)} pour toi ›</a>'


def shown_on(sessions: list[dict]) -> str:
    """Où les sessions du rôle sont affichées : « affichée sur portable », sans le nom d'un rendu inconnu."""
    renders = dict.fromkeys(name for s in sessions for name in s.get("renders") or [])
    named = [name for name in renders if name != UNKNOWN_RENDER]
    if named:
        return f"affichée sur {', '.join(named)}"
    return "affichée" if renders else ""


def role_row(role: dict, asked: list[dict], depth: int = 0) -> str:
    """Un rôle, décalé de `depth` managers ; `asked` : ses demandes à la personne. Un rang : yah le tient ;
    sans rang, seule une session le nomme."""
    who = esc(role["role"])
    if role["rank"] is not None:
        who = f'<a href="{esc(role_link(role["role"]))}">{who}</a>'
    sub = "" if role["card"] else '<span>sans fiche</span>'
    if role["open"]:
        sign, said = STATES[state_of(role)]
        last = max(map(since, role["open"]))
        shown = shown_on(role["open"])
        where = " · ".join(dict.fromkeys(s["machine"] for s in role["open"]))
        command = next((c for c in map(join_command, role["open"]) if c), "")
        cmd_label, see = "Rejoindre", "".join(map(open_links, role["open"]))
        when = f'{age(last)}{f" · {shown}" if shown else ""}'
        closed = ""
    else:
        sign, said = "off", "fermé"
        resume = role["resume"]
        where = resume["machine"] if resume else "—"
        when = f"fermé {moment(resume['closedAt'])}" if resume else NEVER
        command = f"↺ {resume_command(resume)}" if resume else ""
        cmd_label, see, closed = "Reprendre", "", " closed"
    counts = counted(role)
    tasks = "".join((current(role), f'<span class="counts">{esc(counts)}</span>' if counts else ""))
    cmd = (f'<span class="cmd-label">{cmd_label}</span><code class="cmd" title="{esc(command)}">{esc(command)}</code>'
           if command else "")
    dot = sign if sign != "idle" else ""
    return (f'<div class="role{closed}"><span class="c-who" style="padding-left: {depth * 20}px"><span class="avatar" aria-hidden="true">{esc(initials(role["role"]))}'
            f'<span class="dot {dot}"></span></span><span class="name"><b>{who}</b>{sub}</span></span>'
            f'<span class="c-state st-{sign if sign != "off" else "idle"}">{esc(said)} <span class="when">· {esc(when)}</span></span>'
            f'<span class="c-where">{esc(where)}</span><span class="c-last">{esc(when)}</span>'
            f'<span class="c-for">{for_person(asked)}{tasks}</span><span class="c-cmd">{see}{cmd}</span></div>')


def columns() -> str:
    return ('<div class="role cols" aria-hidden="true"><span>Rôle</span><span>État</span><span>Machine</span>'
            '<span>Depuis</span><span>Demandes</span><span>Voir, rejoindre ou reprendre</span></div>')


def tabs(current: str, active: int, archived: int) -> str:
    """Les projets actifs ou archivés, et créer un projet."""
    return ('<div class="actions"><nav class="tabs" aria-label="Projets">' + "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if page == current else ""}>{name} · {count}</a>'
        for page, name, href, count in (("equipe", "Actifs", "/equipe", active), ("archives", "Archivés", "/archives", archived)))
        + '</nav><a class="btn primary" href="/projets/nouveau">Nouveau projet</a></div>')


def pressing(roles: list[dict]) -> str:
    """L'état de son rôle le plus pressant : qui attend la personne, sinon au travail, au repos, fermé."""
    opened = [(WAITING_FIRST.index(state_of(one)), one["role"]) for one in roles if one["open"]]
    if not opened:
        return '<span class="press st-idle"><span class="dot off" aria-hidden="true"></span>aucun ouvert</span>'
    rank, name = min(opened, key=lambda pair: pair[0])
    sign, said = STATES[WAITING_FIRST[rank]]
    who = f" · {name}" if WAITING_FIRST[rank] == "waiting" else ""
    return f'<span class="press st-{sign}"><span class="dot {sign if sign != "idle" else ""}" aria-hidden="true"></span>{esc(said + who)}</span>'


def project_row(name: str, roles: list[dict], asked: dict[str, list[dict]]) -> str:
    count, opened = len(roles), sum(1 for one in roles if one["open"])
    said = f'{count} rôle{"s" if count > 1 else ""}' + (f' · {opened} ouvert{"s" if opened > 1 else ""}' if opened else "")
    halted = sum(1 for one in roles if one["stalledSince"])
    said += f" · {halted} à l'arrêt" if halted else ""
    return (f'<div class="proj"><a href="{esc(project_link(name))}" style="font-weight: 600; font-size: 15px">{esc(group_label(name))}</a>'
            f'<span class="small muted">{said if count else "aucun rôle"}</span>{pressing(roles)}'
            f'<span class="small">{for_person([one for role in roles for one in asked.get(role["role"], [])])}</span></div>')


def asked_by(waiting: list[dict]) -> dict[str, list[dict]]:
    """Par rôle, ses demandes ouvertes à la personne."""
    found: dict[str, list[dict]] = {}
    for one in filter(is_asked, waiting):
        found.setdefault(one["author"], []).append(one)
    return found


def tile(one: dict) -> str:
    sign = sign_of(one)
    return (f'<a class="tile" href="/boite/{one["id"]}"><span class="kind st-{sign if sign != "off" else "idle"}">'
            f'<span class="dot {sign}" aria-hidden="true"></span>{esc(kind_of(one))}</span>'
            f'<b style="line-height: 1.35">{esc(one["subject"])}</b>'
            f'<span class="small muted">{number(one)} · {esc(one["author"] or "sans rôle")} · {esc(ago(one["last"]["at"]))}</span></a>')


def index(person, team: dict, projects: list[dict], waiting: list[dict], starred: list[dict]) -> str:
    """`projects` : tous les projets, avec leur statut ; ceux qui n'ont aucun rôle se montrent aussi.
    `waiting` : les en-têtes de ce qui attend la personne ; `starred` : ceux des demandes auxquelles elle tient."""
    active = [row["name"] for row in projects if row["status"] == "active"]
    known = {*active, "_"}
    roles = [r for g in team["groups"] for r in g["roles"]]
    sessions = [s for r in roles for s in r["open"]] + team["alone"]["open"]
    working = sum(1 for s in sessions if activity(s) == "working")
    asked = asked_by(waiting)
    machines = team["machines"]
    stats = (f'<dl class="stats"><div><dt>Ouvertes</dt><dd>{len(sessions)}</dd></div>'
             f'<div><dt>Au travail</dt><dd class="st-run">{working}</dd></div>'
             f'<div><dt>T\'attendent</dt><dd class="st-wait">{person.waiting}</dd></div>'
             f'<div><dt>Machines</dt><dd>{len(machines)} <span class="small muted" style="font-weight: 400">'
             f'{esc(" · ".join(m["machine"] for m in machines))}</span></dd></div></dl>')
    waits = (f'<section aria-labelledby="atoi"><h2 id="atoi" class="label">T\'attendent</h2><div class="tiles">'
             f'{"".join(map(tile, first_asked(waiting)))}</div></section>') if waiting else ""
    waits += of_person(starred, {one["role"]: one for one in roles})
    listed = [g for g in team["groups"] if g["group"] in known]
    named = {g["group"] for g in listed}
    rows = "".join(project_row(g["group"], g["roles"], asked) for g in listed) + "".join(
        project_row(name, [], asked) for name in sorted(active) if name not in named)
    groups = (f'<section><div class="head"><h2>Projets</h2></div><div class="proj cols" aria-hidden="true"><span>Projet</span>'
              f'<span>Rôles</span><span>Le plus pressant</span><span>Pour toi</span></div>{rows}</section>') if rows else ""
    # Des sessions ouvertes sous un rôle ou un projet que yah ne tient pas : elles restent visibles.
    strays = [one for g in team["groups"] if g["group"] not in known for one in g["roles"]]
    if strays:
        groups += (f'<section><div class="head"><h2>Hors projet</h2></div>{columns()}'
                   f'{"".join(role_row(one, asked.get(one["role"], [])) for one in strays)}</section>')
    alone = "".join(
        f'<li class="line small"><span>{esc(s.get("name") or s["sid"][:8])} · {esc(said_of(s)[1])}'
        f'{f" · <code class=\"muted\">{esc(s["cwd"])}</code>" if s.get("cwd") else ""}</span>'
        f'<span class="muted">{esc(s["machine"])}</span></li>' for s in team["alone"]["open"])
    open_by = {m["machine"]: sum(1 for s in sessions if s["machine"] == m["machine"]) for m in machines}
    seen = "".join(
        f'<li class="line small"><span><span class="dot {"fail" if m["stale"] else "ok"}" aria-hidden="true" '
        f'style="margin-right: 8px"></span>{esc(m["machine"])} · {open_by[m["machine"]]} ouverte'
        f'{"s" if open_by[m["machine"]] > 1 else ""}{" · mod " + esc(m["mod"]) if m.get("mod") else ""}</span><span class="muted">'
        f'{"muette · dernière publication " if m["stale"] else "publie · "}{esc(ago(m["published_at"]))}</span></li>' for m in machines)
    body = (f'<div class="actions" style="justify-content: space-between; align-items: flex-end; gap: 24px">'
            f'<div><h1>Équipe</h1><p class="lead">Tes projets, leurs rôles, et ce qui t\'attend.</p></div>'
            f'{tabs("equipe", len(active), len(projects) - len(active))}</div>{stats}{waits}{groups or "<p class=\"muted\">Aucun projet.</p>"}'
            f'<div class="duo"><section><h2 class="label">Sans rôle</h2><ul class="items">'
            f'{alone or "<li class=\"line small muted\">Aucune session ouverte sans rôle.</li>"}</ul></section>'
            f'<section><h2 class="label">Machines</h2><ul class="items">{seen}</ul></section></div>')
    return shell("yah · équipe", person, body, "equipe", style=CSS)
