"""Le rendu HTML de la copie d'écran (routes/screens.py) : mêmes règles que ui.py, tout est échappé, aucun
script ; la page se recharge seule."""
from .ui import ago, crumbs, esc, role_link, shell

REFRESH_S = 3
CSS = """
main { max-width: none; }
.screen { margin: 0; padding: 14px 16px; border: 1px solid var(--bd); border-radius: 8px; background: var(--card);
  font: 12px/1.35 var(--mono); white-space: pre; overflow-x: auto; }
"""


def page(person, session: dict, machine: str, screen, start: int, is_over: bool) -> str:
    name = session.get("role") or session.get("name") or session["sid"][:8]
    here = f"/ecran/{session['sid']}"
    if is_over:
        shown = (f'<p class="muted" style="margin: 0">La copie s\'est arrêtée après 10 minutes.</p>'
                 f'<div><a class="btn primary" href="{here}">Reprendre</a></div>')
    elif screen.text is None:
        shown = f'<p class="muted" style="margin: 0">J\'attends la copie de {esc(machine)}, quelques secondes…</p>'
    else:
        shown = f'<pre class="screen">{esc(screen.text)}</pre>'
    when = "" if is_over or screen.at_ms is None else f" · copié {ago(screen.at_ms)}"
    link = (f'<a class="btn" href="{esc(session["link"])}" target="_blank" rel="noopener">Ouvrir dans Claude</a>'
            if session.get("link") else "")
    back = (name, role_link(session["role"])) if session.get("role") else (name, None)
    body = (f'{crumbs(("Équipe", "/equipe"), back, ("Écran", None))}'
            f'<div class="actions" style="justify-content: space-between; align-items: flex-end"><div><h1>Écran de {esc(name)}</h1>'
            f'<p class="lead">{esc(machine)}{esc(when)} · lecture seule, rien n\'est gardé</p></div>{link}</div>{shown}')
    head = "" if is_over else f'<meta http-equiv="refresh" content="{REFRESH_S};url={here}?depuis={start}">'
    return shell(f"Écran de {name} · yah", person, body, "equipe", style=CSS, head=head)
