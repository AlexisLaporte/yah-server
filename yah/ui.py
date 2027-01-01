"""Le gabarit des pages de la personne (équipe, boîte, fiches) et le rendu des fiches (routes/edit.py).

Aucune donnée n'y entre sans être échappée, aucun script (la politique de contenu n'en admet pas).
Le style est neutre, à plat, un seul accent, clair et sombre par prefers-color-scheme ; noms, signes et couleurs :
docs/lexique.md.
"""
import html
import time
import urllib.parse
from datetime import datetime, timezone

from . import settings
from .auth import CENTRE
from .rules import PERSON

KIND_LABELS = {"brief": "Brief", "chantier": "En cours"}

CSS = """
:root { color-scheme: light dark;
  --desk: #ffffff; --card: #f2f2f2; --hair: #ececec; --bd: #e0e0e0; --ink: #252423; --mute: #5f5f5d;
  --primary: #101011; --on: #ffffff; --run: #1f6dba; --review: #8a6209; --review-dot: #f0b41e;
  --idle: #6a6a63; --idle-dot: #a3a39c; --fail: #c43708; --fail-dot: #d63d0a; --ok: #8aa620;
  --good: #1e7a3a; --good-bg: #e6f4ea; --bad-bg: #fbe9e7;
  --g-turquoise: #00757d; --g-violet: #7a35d6; --g-rose: #c2256e; --g-sable: #7d5a45; --g-olive: #5c6b00;
  --g-bleu: #2456d6; --g-vert: #1f7a34; --g-orange: #a34e00; --g-rouge: #b3261e;
  --font: Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
@media (prefers-color-scheme: dark) { :root {
  --desk: #080707; --card: #252528; --hair: #262628; --bd: #303032; --ink: #e3e3e3; --mute: #a1a1a2;
  --primary: #f2f2ef; --on: #141210; --run: #63aaf0; --review: #f0b41e; --review-dot: #f0b41e;
  --idle: #9c9c94; --idle-dot: #6f6f68; --fail: #f2724a; --fail-dot: #f2724a; --ok: #9ec95f;
  --good: #7bd88f; --good-bg: #17301f; --bad-bg: #3a1d1b;
  --g-turquoise: #00d7af; --g-violet: #af87ff; --g-rose: #ff87af; --g-sable: #d7af87; --g-olive: #d7d75f;
  --g-bleu: #5f87ff; --g-vert: #87d787; --g-orange: #ff8700; --g-rouge: #ff5f5f; } }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; font: 14px/1.5 var(--font); color: var(--ink); background: var(--desk); }
a { color: var(--primary); text-decoration: none; } a:hover { text-decoration: underline; }
:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
button, input, select, textarea { font: inherit; color: inherit; }
code { font-family: var(--mono); font-size: 12px; }
.bar { display: flex; align-items: center; gap: 4px; padding: 10px 20px; border-bottom: 1px solid var(--hair); flex-wrap: wrap; }
.brand { font-weight: 700; font-size: 17px; letter-spacing: -.01em; padding-right: 12px; color: var(--ink); }
.nav { display: flex; gap: 2px; }
.nav a { display: flex; align-items: center; gap: 6px; height: 36px; padding: 0 12px; border-radius: 999px; color: var(--mute); }
.nav a:hover { text-decoration: none; color: var(--ink); }
.nav a[aria-current] { background: var(--card); color: var(--ink); font-weight: 600; }
.count { min-width: 18px; height: 18px; padding: 0 5px; border-radius: 999px; background: var(--primary); color: var(--on);
  font-size: 11px; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; }
.search { flex: 1; display: flex; justify-content: center; min-width: 200px; margin: 0 16px; }
.search input { width: 100%; max-width: 420px; height: 36px; padding: 0 14px; border: 1px solid var(--bd); border-radius: 999px; background: var(--desk); }
.me { display: inline-flex; align-items: center; min-height: 40px; padding: 0 4px; font-size: 13px; color: var(--mute); }
main { max-width: 1240px; margin: 0 auto; padding: 28px 24px 56px; display: flex; flex-direction: column; gap: 32px; }
main.narrow { max-width: 760px; }
h1 { margin: 0; font-size: 28px; line-height: 1.15; letter-spacing: -.03em; font-weight: 700; }
.lead { margin: 6px 0 0; color: var(--mute); }
.label { margin: 0 0 4px; font-size: 13px; font-weight: 600; }
.small { font-size: 13px; } .muted { color: var(--mute); }
.num { color: var(--mute); font-weight: 400; font-variant-numeric: tabular-nums; white-space: nowrap; }
.crumbs { font-size: 13px; color: var(--mute); } .crumbs a { color: var(--mute); }
.head { display: flex; align-items: baseline; gap: 16px; flex-wrap: wrap; padding-bottom: 8px; border-bottom: 1px solid var(--ink); }
.head h2 { margin: 0; font-size: 20px; letter-spacing: -.02em; font-weight: 700; }
.head .links { margin-left: auto; display: flex; gap: 14px; font-size: 13px; }
.dot { display: inline-block; flex: none; width: 8px; height: 8px; border-radius: 999px; background: var(--idle-dot); }
.dot.run { background: var(--run); } .dot.wait { background: var(--review-dot); } .dot.fail { background: var(--fail-dot); }
.dot.ok { background: var(--ok); } .dot.off { background: transparent; border: 1.5px solid var(--idle-dot); }
.st-run { color: var(--run); } .st-wait { color: var(--review); } .st-idle { color: var(--idle); } .st-fail { color: var(--fail); }
.items { list-style: none; margin: 0; padding: 0; }
.items > li { border-top: 1px solid var(--hair); } .items > li:first-child { border-top: 0; }
.line { display: flex; justify-content: space-between; gap: 12px; padding: 6px 0; }
.demand { border-left: 3px solid transparent; padding-left: 10px; } .demand.fail { border-left-color: var(--fail-dot); }
.demand.wait { border-left-color: var(--review-dot); }
.star { border: 0; background: none; padding: 4px 6px; font: inherit; font-size: 16px; line-height: 1; color: var(--mute); cursor: pointer; }
.star:hover, .star.on { color: var(--ink); }
.msg { display: flex; gap: 12px; padding: 12px 8px; margin: 0 -8px; border-radius: 8px; color: var(--ink); }
.msg:hover { background: var(--card); text-decoration: none; }
.msg .dot { margin-top: 7px; }
.msg .subject { display: block; font-size: 15px; line-height: 1.3; }
.msg .subject.strong { font-weight: 600; }
.msg .meta { display: block; font-size: 13px; color: var(--mute); }
.btn { display: inline-flex; align-items: center; justify-content: center; min-height: 40px; padding: 0 18px; border-radius: 999px;
  border: 1px solid var(--bd); background: transparent; font-weight: 600; cursor: pointer; }
.btn.primary { background: var(--primary); color: var(--on); border-color: var(--primary); }
.btn.danger { color: var(--fail); }
.btn.block { width: 100%; min-height: 48px; font-size: 15px; }
.field { width: 100%; padding: 8px 12px; border: 1px solid var(--bd); border-radius: 8px; background: var(--desk); }
textarea.field { resize: vertical; }
textarea.code { min-height: 62vh; padding: 16px 18px; font: 13px/1.6 var(--mono); tab-size: 2; }
textarea[readonly] { background: var(--card); }
.actions { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
details > summary { cursor: pointer; list-style: none; display: flex; justify-content: space-between; align-items: center; gap: 12px; min-height: 44px; }
details > summary::-webkit-details-marker { display: none; }
.note { padding: 8px 12px; border-radius: 8px; margin: 0; font-size: 13px; }
.note.good { color: var(--good); background: var(--good-bg); } .note.bad { color: var(--fail); background: var(--bad-bg); }
.chip { display: inline-flex; align-items: center; gap: 6px; height: 24px; padding: 0 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.chip.wait { background: color-mix(in srgb, var(--review-dot) 18%, transparent); color: var(--review); }
.chip.fail { background: color-mix(in srgb, var(--fail-dot) 14%, transparent); color: var(--fail); }
.chip.idle { background: var(--card); color: var(--mute); }
.texts { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 32px 40px; }
.split { display: flex; flex-wrap: wrap; gap: 32px; align-items: flex-start; }
.split > .main { flex: 999 1 560px; min-width: 0; } .split > aside { flex: 1 1 240px; }
.history { list-style: none; margin: 0; padding: 0; font-size: 13px; }
.history li { display: flex; gap: 10px; padding: 8px 0; border-top: 1px solid var(--hair); }
.history .current { font-weight: 600; }
mark { background: color-mix(in srgb, var(--review-dot) 35%, transparent); color: inherit; border-radius: 3px; }
@media (max-width: 1023px) {
  body { padding-bottom: calc(56px + env(safe-area-inset-bottom)); } .bar > .search { margin: 0 8px; min-width: 0; }
  .nav.pages { position: fixed; inset: auto 0 0; z-index: 5; display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 0; white-space: nowrap; background: var(--desk); border-top: 1px solid var(--bd); padding-bottom: env(safe-area-inset-bottom); }
  .nav.pages a { justify-content: center; height: 54px; padding: 0; border-radius: 0; background: none; } .bar:not(:has(.search)) { justify-content: space-between; } }
@media (max-width: 640px) {
  .bar { padding: 10px 12px; } .brand { padding-right: 4px; } .nav { gap: 0; } .nav a { padding: 0 8px; }
  main { padding: 20px 16px 32px; gap: 24px; } h1 { font-size: 24px; } }
.prose { display: grid; gap: 12px; min-width: 0; overflow-wrap: anywhere; } .prose p, .prose blockquote { margin: 0; white-space: pre-line; } .prose h3 { margin: 6px 0 0; font-size: 15px; font-weight: 700; }
.prose ul { margin: 0; padding-left: 20px; display: grid; gap: 6px; } .prose li { white-space: pre-line; } .prose li.deep { margin-left: 20px; } .prose li.num { list-style: none; }
.prose blockquote { border-left: 2px solid var(--bd); padding-left: 12px; color: var(--mute); } .prose code { font-family: ui-monospace, monospace; font-size: .92em; } .prose pre { margin: 0; overflow-x: auto; background: var(--card); border-radius: 10px; padding: 12px; font-size: 13px; }
"""

# Le menu, le même partout (site/src/components/Shell.tsx a le sien, à l'identique).
PAGES = (("a-faire", "Pour moi", "/a-faire"), ("equipe", "Groupes", "/equipe"), ("historique", "Activité", "/historique"))
# Les pages rangées sous l'une des trois.
UNDER = {"boite": "a-faire", "taches": "equipe"}
# Avec les nouveaux écrans (settings.has_screens), quatre lieux ; « Groupes » garde la marque des pages d'un groupe.
PLACES = (("a-faire", "Pour moi", "/a-faire"), ("agents", "Agents", "/equipe"), ("taches", "Tâches", "/taches"), ("equipe", "Groupes", "/groupe"))
UNDER_PLACES = {"boite": "a-faire", "historique": "taches"}


def esc(value: object) -> str:
    return html.escape(str(value))


def number(one: dict) -> str:
    """Le numéro d'un fil, pour en parler à une session (« termine 718 ») : ses trois derniers chiffres, le reste au survol."""
    return f'<span class="num" title="n° {one["id"]}">n° {str(one["id"])[-3:]}</span>'


def when(moment: datetime) -> str:
    local = moment.astimezone(settings.timezone())
    today = datetime.now(settings.timezone()).date()
    return local.strftime("%H:%M") if local.date() == today else local.strftime("%d/%m/%Y %H:%M")


def moment(at_ms: int) -> str:
    return when(datetime.fromtimestamp(at_ms / 1000, timezone.utc))


def ago(at_ms: int) -> str:
    """« il y a 3 min » dans l'heure, sinon l'heure ou la date."""
    seconds = int(time.time() - at_ms / 1000)
    if seconds < 60:
        return "à l'instant" if seconds < 10 else f"il y a {seconds} s"
    if seconds < 3600:
        return f"il y a {seconds // 60} min"
    return moment(at_ms)


def age(at_ms: int) -> str:
    """Depuis combien de temps : « il y a 3 min », « il y a 7 h », « il y a 5 j »."""
    hours = int(time.time() - at_ms / 1000) // 3600
    return ago(at_ms) if hours < 1 else f"il y a {hours} h" if hours < 24 else f"il y a {hours // 24} j"


def span(seconds: float) -> str:
    """Une durée : « 40 s », « 25 min », « 3 h », « 5 j »."""
    minutes = int(seconds) // 60
    if minutes < 1:
        return f"{int(seconds)} s"
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" if minutes < 1440 else f"{minutes // 1440} j"


def lasting(since_ms: int) -> str:
    """Depuis combien de temps, en durée."""
    return span(time.time() - since_ms / 1000)


def actor(name: str | None) -> str:
    """Le nom montré d'un acteur, à la personne qui lit la page."""
    return "toi" if name == PERSON else name or "sans rôle"


def crumbs(*steps: tuple[str, str | None]) -> str:
    inner = " › ".join(f'<a href="{esc(href)}">{esc(name)}</a>' if href else esc(name) for name, href in steps)
    return f'<nav class="crumbs" aria-label="Fil d\'Ariane">{inner}</nav>'


def author(row: dict) -> str:
    if row["author_role"] is None and row["author_session"] == CENTRE:
        return f"centre · {row['author_machine']}"
    who = row["author_role"] or row["author_machine"]
    return f"{who} · {row['author_machine']}" if row["author_role"] else who


def link(group: str, kind: str, name: str = "", version: int | None = None) -> str:
    params = {k: v for k, v in (("name", name), ("v", version)) if v}
    query = f"?{urllib.parse.urlencode(params, quote_via=urllib.parse.quote)}" if params else ""
    return f"/edit/{urllib.parse.quote(group)}/{kind}{query}"


def project_link(group: str) -> str:
    return f"/projet/{urllib.parse.quote(group, safe='')}"


def role_link(name: str) -> str:
    return f"/role/{urllib.parse.quote(name, safe='')}"


def history_link(**given: str) -> str:
    """L'historique d'un projet (`group`) ou d'un rôle (`role`), toutes familles."""
    query = urllib.parse.urlencode({"voir": "tout", **{{"group": "projet"}.get(name, name): value for name, value in given.items()}})
    return f"/historique?{query}"


def label(kind: str, name: str) -> str:
    return name if kind == "role" else KIND_LABELS.get(kind, kind)


def tinted(color: str | None) -> str:
    """L'attribut qui donne au nom d'un groupe sa couleur (projects.COLORS) ; rien s'il n'en a pas."""
    return f' style="color: var(--g-{esc(color)})"' if color else ""


def group_label(group: str | None) -> str:
    return "Agents transverses" if group == "_" else "Sans groupe" if group is None else group


def note(kind: str, text: str) -> str:
    return f'<p class="note {kind}" role="status">{esc(text)}</p>'


def bar(current: str, name: str, waiting: int = 0, search: str = '<span style="flex: 1"></span>', account: str = "/compte") -> str:
    """L'en-tête de toutes les pages : le menu, en bas de l'écran sur un téléphone, et le nom de la personne, qui mène à son compte."""
    pages, under = (PLACES, UNDER_PLACES) if settings.has_screens() else (PAGES, UNDER)
    links = "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if page == under.get(current, current) else ""}>{said}'
        f'{f"<span class=\"count\">{waiting}</span>" if page == "a-faire" and waiting else ""}</a>'
        for page, said, href in pages)
    return (f'<header class="bar"><a class="brand" href="/a-faire">yah</a><nav class="nav pages" aria-label="Pages">{links}</nav>'
            f'{search}<a class="me" href="{account}">{esc(name)}</a></header>')


def guest_bar(name: str) -> str:
    """L'en-tête d'une personne sans espace à elle : ses groupes et son compte, rien d'autre ne lui est ouvert."""
    return f'<header class="bar"><a class="brand" href="/groupes">yah</a><span style="flex: 1"></span><a class="me" href="/compte">{esc(name)}</a></header>'


def shell(title: str, person, body: str, current: str, query: str = "", narrow: bool = False, style: str = "",
          head: str = "", searches: bool = True) -> str:
    """person : son nom (`name`), le nombre de réponses qu'on attend d'elle (`waiting`) et si elle a une page de compte (`has_account`) ; style : le CSS
    propre à la page, ajouté au commun ; head : ses balises d'en-tête ; searches : faux pour une page qui a
    sa propre recherche."""
    search = ('<form class="search" method="get" action="/edit" role="search"><input type="search" name="q" '
              f'value="{esc(query)}" placeholder="Une tâche (714), un agent, un mot…" aria-label="Chercher"></form>'
              if searches else '<span style="flex: 1"></span>')
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><link rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials">
<meta name="theme-color" content="#101011"><link rel="icon" href="/icon-192.png"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<script src="/push.js" defer></script>{head}<style>{CSS}{style}</style></head><body>
{bar(current, person.name, person.waiting, search, "/compte" if person.has_account else "/reglages")}
<main{' class="narrow"' if narrow else ""}>{body}</main></body></html>"""


def index(person, rows: list[dict], query: str, tasks: str = "", style: str = "", colors: dict[str, str] | None = None) -> str:
    """Les textes en vigueur, par groupe ; filtrés par `query` (nom, groupe ou contenu). Pour une recherche, `tasks` : les
    demandes trouvées, avec leur `style` (ui_tasks.found) ; `colors` : celles des groupes qui en ont une."""
    needle = query.strip().lower()
    groups: dict[str, dict[str, list[dict]]] = {}
    for row in rows:
        hay = f"{row['group_name']} {row['name']} {row['body']}".lower()
        if needle and needle not in hay:
            continue
        section = "Agents" if row["kind"] == "role" else "Groupe"
        groups.setdefault(row["group_name"], {}).setdefault(section, []).append(row)
    blocks = []
    for group, sections in groups.items():
        parts = []
        for section in ("Groupe", "Agents"):
            items = "".join(
                f'<li class="line"><a href="{esc(link(row["group_name"], row["kind"], row["name"]))}">'
                f'{esc(label(row["kind"], row["name"]))}</a>'
                f'<span class="small muted">v{row["version"]} · {esc(when(row["at"]))}</span></li>'
                for row in sections.get(section, []))
            if items:
                title = "" if section == "Groupe" else f'<h3 class="label muted" style="margin-top: 8px">{section}</h3>'
                parts.append(f'{title}<ul class="items">{items}</ul>')
        count = len(sections.get("Agents", []))
        blocks.append(f'<section><div class="head"><h2><a href="{esc(project_link(group))}"{tinted((colors or {}).get(group))}>{esc(group_label(group))}</a></h2><span class="small muted">'
                      f'{count} agent{"s" if count > 1 else ""}</span></div>{"".join(parts)}</section>')
    total = sum(len(items) for sections in groups.values() for items in sections.values())
    lead = (f'{total} texte{"s" if total > 1 else ""} pour « {esc(query)} »' if needle
            else f"{total} textes en vigueur, dans {len(groups)} groupes")
    listed = f'<div class="texts">{"".join(blocks)}</div>' if blocks else '<p class="muted">Aucun texte ne correspond.</p>'
    if needle:
        body = f'<h1>Recherche</h1>{tasks}<section><div class="head"><h2>Fiches et textes</h2><span class="small muted">{lead}</span></div>{listed}</section>'
        return shell("yah · recherche", person, body, "", query, style=style)
    body = f'<div><h1>Fiches et textes</h1><p class="lead small">{lead}</p></div>{listed}'
    return shell("yah · fiches", person, body, "", query)


def text_page(person, group: str, kind: str, name: str, shown: dict | None, history: list[dict],
              body: str, version: int, note: str = "", readonly: bool = False) -> str:
    """Un texte : le formulaire (ou une ancienne version en lecture seule) et son historique."""
    title = label(kind, name)
    heading = f"Fiche de l'agent « {name} »" if kind == "role" else title
    meta = (f'version {shown["version"]} · {esc(author(shown))} · {esc(when(shown["at"]))}' if shown
            else "nouveau texte")
    if readonly:
        editor = (f'<textarea class="field code" readonly spellcheck="false" aria-label="Texte">\n{esc(body)}</textarea>'
                  + (f'<div class="actions"><a class="btn" href="{esc(link(group, kind, name))}">Revenir à la version en vigueur</a></div>'
                     if history and shown["version"] != history[-1]["version"] else ""))
    else:
        editor = (f'<form method="post" action="{esc(link(group, kind, name))}" class="actions" style="flex-direction: column; align-items: stretch">'
                  f'<input type="hidden" name="version" value="{version}">'
                  f'<textarea class="field code" name="body" spellcheck="false" aria-label="Texte">\n{esc(body)}</textarea>'
                  f'<div class="actions"><button class="btn primary" type="submit">Enregistrer dans yah</button>'
                  f'<span class="small muted">Chaque enregistrement crée une version, signée {esc(person.name)}.</span></div></form>')
    current = max((row["version"] for row in history), default=0)
    versions = "".join(
        f'<li class="{"current" if row["version"] == current else ""}">'
        f'<a href="{esc(link(group, kind, name, None if row["version"] == current else row["version"]))}" style="flex: none; width: 32px">v{row["version"]}</a>'
        f'<span>{esc(author(row))}{" · supprimée" if row["deleted"] else ""}{" · en vigueur" if row["version"] == current else ""}'
        f'<br><span class="muted">{esc(when(row["at"]))}</span></span></li>'
        for row in reversed(history))
    side = (f'<aside><h2 class="label">Historique</h2><ul class="history">{versions}</ul></aside>' if history
            else '<aside><h2 class="label">Historique</h2><p class="small muted">Aucune version.</p></aside>')
    of_role = f' › <a href="{esc(role_link(name))}">{esc(name)}</a>' if kind == "role" else ""
    tasks = f'<a style="font-weight: 600" href="/equipe/{urllib.parse.quote(name, safe="")}">Ses tâches, et lui écrire ›</a>' if kind == "role" else ""
    page = (f'<nav class="crumbs" aria-label="Fil d\'Ariane"><a href="/equipe">Groupes</a> › '
            f'<a href="{esc(project_link(group))}">{esc(group_label(group))}</a>{of_role} › {"Fiche" if kind == "role" else esc(title)}</nav>'
            f'<div><h1>{esc(heading)}</h1><p class="lead small">{meta}</p>{tasks}</div>{note}'
            f'<div class="split"><div class="main">{editor}</div>{side}</div>')
    return shell(f"{title} · yah", person, page, "equipe")


def missing_page(why: str) -> str:
    """Rien à cette adresse ; `why` : ce qui y manque, si on le sait."""
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>Page introuvable · yah</title><meta name="theme-color" content="#101011"><style>{CSS}</style></head><body>
<header class="bar"><a class="brand" href="/a-faire">yah</a></header>
<main class="narrow"><h1>Cette page n'existe pas</h1><p class="lead">{esc(why[:1].upper() + why[1:]) + "." if why else "L'adresse est peut-être incomplète, ou ce qu'elle montrait a changé de place."}</p>
<div class="actions"><a class="btn primary" href="/a-faire">Revenir à « Pour moi »</a></div></main></body></html>"""
