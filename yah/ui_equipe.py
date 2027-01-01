"""Le rendu HTML d'un rôle et de sa session, dans les pages d'un projet, d'un rôle et d'une demande : mêmes règles que ui.py,
tout est échappé, aucun script. Noms, signes et couleurs : docs/lexique.md. L'accueil est dans site/."""
import shlex
import urllib.parse

from .routes.sessions import UNKNOWN_RENDER
from .team import activity, role_state, since
from .threads import is_asked
from .ui import age, esc, moment, number, role_link
from .ui_demands import heat, rest_said

# L'état d'une session : (classe du signe, nom montré). « attend ta réponse » couvre question et reply.
STATES = {"working": ("run", "au travail"), "waiting": ("wait", "attend ta réponse"), "idle": ("idle", "au repos")}
# yah ne garde que deux jours une session fermée : au-delà, il ne sait pas si le rôle a déjà tourné.
NEVER = "aucune session depuis deux jours"

CSS = """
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
.folded > summary { color: var(--mute); font-size: 13px; padding: 0 8px; border-top: 1px solid var(--hair); justify-content: flex-start; }
@media (max-width: 900px) {
  .role { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "who where" "state state" "for for" "cmd cmd";
    gap: 4px 12px; padding: 12px 0; border-radius: 0; }
  .role:hover { background: none; } .role.cols { display: none; }
  .c-state, .c-for, .c-cmd { padding-left: 42px; } .c-last { display: none; } .c-where { color: var(--mute); }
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
    """Vide si sa conversation n'existe plus."""
    if not resume["resumable"]:
        return ""
    command = f"claude --resume {resume['sid']}"
    return f"cd {shlex.quote(resume['cwd'])} && {command}" if resume.get("cwd") else command


def page_link(name: str) -> str:
    """La page d'un rôle dans l'application : le bouton qui l'ouvre y est."""
    return f"/equipe/{urllib.parse.quote(name, safe='')}"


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


def startup_said(startup) -> str:
    """Sa session n'a pas démarré : la question qui l'arrête, et où y répondre."""
    if startup.reason == "trust" and startup.folder:
        return f"Sa session attend ta réponse sur {startup.machine}\u00a0: faire confiance au dossier {startup.folder}\u00a0?"
    return f"Sa session attend ta réponse à son écran, sur {startup.machine}."


def carrier_session(role: dict) -> str:
    """La session d'un rôle, à ouvrir dans Claude, ou pourquoi elle ne s'ouvre pas : sur la page d'une demande qu'il porte."""
    if not role["open"]:
        if startup := role["door"]["startup"]:
            return f'<p class="small" style="margin: 0; overflow-wrap: anywhere">{esc(startup_said(startup))}</p>'
        return '<p class="small muted" style="margin: 0">Sa session est fermée : elle lira ton message en se rouvrant.</p>'
    shown = []
    for one in role["open"]:
        said = f"Sa session : {said_of(one)[1]}, sur {one['machine']}"
        button = ""
        if one.get("link"):
            button = f'<a class="btn" href="{esc(one["link"])}" target="_blank" rel="noopener">Ouvrir la session</a>'
        else:
            said += " (pas de lien vers Claude)"
        screen = f'<a class="small" href="/ecran/{esc(one["sid"])}">Écran ›</a>' if one.get("terminal") else ""
        shown.append(f'<div class="actions">{button}{screen}<span class="small muted">{esc(said)}</span></div>')
    return "".join(shown)


def counted(role: dict) -> str:
    """Ses demandes en comptes : ce qui n'est pas rangé, ses deux files, et ce qu'il attend."""
    counts = {**role["counts"], "news": role["counts"]["news"] - role["counts"]["infos"]}
    words = (("news", "nouvelle"), ("infos", "info"), ("now", "maintenant"), ("later", "plus tard"), ("waiting", "attendue"))
    return " · ".join(f"{counts[place]} {word}{'s' if place in ('news', 'infos', 'waiting') and counts[place] > 1 else ''}"
                      for place, word in words if counts[place])


def current(role: dict) -> str:
    """Sa demande en cours, qui s'ouvre : l'étoile de la personne, son urgence en couleur, et pourquoi elle n'avance pas."""
    one, rest = role["now"], rest_said(role)
    if one is None:
        return ""
    return (f'<a class="doing demand {heat(one)}" href="/demande/{one["id"]}">{"★ " if one["starred"] else ""}{number(one)} {esc(one["subject"])}</a>'
            f'{f"<span class=\"small muted\">{rest}</span>" if rest else ""}')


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
    elif startup := role["door"]["startup"]:
        sign, said = STATES["waiting"]
        where, when, command, cmd_label, closed = startup.machine, "arrêté au démarrage", "", "", ""
        see = f'<span class="small" style="overflow-wrap: anywhere">{esc(startup_said(startup))}</span>'
    else:
        sign, said = "off", "fermé"
        resume = role["resume"]
        where = resume["machine"] if resume else "—"
        when = f"fermé {moment(resume['closedAt'])}" if resume else NEVER
        command = f"↺ {resume_command(resume)}" if resume and resume["resumable"] else ""
        cmd_label, closed = "Reprendre", " closed"
        see = f'<span class="see"><a href="{esc(page_link(role["role"]))}">Ouvrir ›</a></span>' if role["door"]["canOpen"] else ""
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
    return ('<div class="role cols" aria-hidden="true"><span>Agent</span><span>État</span><span>Machine</span>'
            '<span>Depuis</span><span>Demandes</span><span>Voir, rejoindre ou reprendre</span></div>')


def tabs(current: str, active: int, archived: int) -> str:
    """Les projets actifs ou archivés, et créer un projet."""
    return ('<div class="actions"><nav class="tabs" aria-label="Groupes">' + "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if page == current else ""}>{name} · {count}</a>'
        for page, name, href, count in (("equipe", "Actifs", "/equipe", active), ("archives", "Archivés", "/archives", archived)))
        + '</nav><a class="btn primary" href="/projets/nouveau">Créer un groupe</a></div>')


def asked_by(waiting: list[dict]) -> dict[str, list[dict]]:
    """Par rôle, ses demandes ouvertes à la personne."""
    found: dict[str, list[dict]] = {}
    for one in filter(is_asked, waiting):
        found.setdefault(one["author"], []).append(one)
    return found
