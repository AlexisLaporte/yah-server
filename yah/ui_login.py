"""Les pages de connexion : par mot de passe (entry.py), ou par le service de connexion (host.py)."""
from urllib.parse import quote

from .ui import CSS, bar, esc, guest_bar, when


def login_page(target: str, note: str = "") -> str:
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>Connexion · yah</title><meta name="theme-color" content="#101011"><style>{CSS}</style></head><body>
<header class="bar"><span class="brand">yah</span></header>
<main class="narrow"><h1>Connexion</h1>{note}
<form class="stack" method="post" action="/entrer"><input type="hidden" name="vers" value="{esc(target)}">
<label class="stack" style="gap: 4px"><b>Mot de passe</b>
<input class="field" type="password" name="password" autocomplete="current-password" required autofocus></label>
<div class="actions"><button class="btn primary" type="submit">Se connecter</button></div></form></main></body></html>"""


def signin_page(target: str, note: str = "") -> str:
    """Celle du service en ligne (host.py) : on prouve qui l'on est ailleurs, puis on revient ici."""
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>Connexion · yah</title><meta name="theme-color" content="#101011"><style>{CSS}</style></head><body>
<header class="bar"><span class="brand">yah</span></header>
<main class="narrow"><h1>Connexion</h1>{note}
<div class="actions"><a class="btn primary" href="/entrer/aller?vers={quote(target, safe='')}">Se connecter</a></div>
<p class="small muted">yah s'ouvre sur invitation : sans compte, on n'entre pas encore. <a href="https://yah.run">Ce qu'est yah ›</a></p></main></body></html>"""


def mail_section(mail: dict | None) -> str:
    """Le récapitulatif par e-mail (post.py) ; rien pour un compte qui n'en reçoit pas."""
    if mail is None:
        return ""
    is_on = mail["stopped_at"] is None
    said = (f"Un par heure au plus, à <b style='overflow-wrap: anywhere'>{esc(mail['address'])}</b>, seulement s'il y a du nouveau : une tâche pour toi, ou une réponse à tes demandes." if mail["address"]
            else "Aucun e-mail ne part encore : yah n'a pas ton adresse. Déconnecte-toi, puis reconnecte-toi, pour qu'il la prenne.") if is_on else "Arrêté : aucun e-mail ne part."
    return f"""<h2 id="courriel" style="margin: 18px 0 0; font-size: 17px">Récapitulatif par e-mail</h2><ul class="items"><li class="line"><span>{said}</span>
<form method="post" action="/compte/courriel"><button class="btn" name="gesture" value="{"arreter" if is_on else "reprendre"}" type="submit">{"Arrêter" if is_on else "Reprendre"}</button></form></li></ul>"""


def account_page(name: str, assistants: list[tuple], address: str, mail: dict | None = None, has_space: bool = True) -> str:
    """`assistants` : (application, nom, depuis quand elle entre, ou rien) ; `has_space` : faux, la page ne mène qu'à ce qui lui est ouvert."""
    rows = "".join(
        f"""<li class="line"><span><b>{esc(called)}</b> <span class="small muted">{f"ouvert · {when(since)}" if since else "fermé"}</span></span>
<form method="post" action="/compte/assistant"><input type="hidden" name="client" value="{esc(client)}">
<button class="btn" name="gesture" value="{"fermer" if since else "ouvrir"}" type="submit">{"Fermer" if since else "Ouvrir"}</button></form></li>"""
        for client, called, since in assistants)
    own = f"""<h2 style="margin: 18px 0 0; font-size: 17px">Tes assistants</h2><p>Un assistant ouvert lit tes choses à faire, en ajoute et en clôt. Il ne voit ni tes sessions, ni tes messages, et n'approuve rien.
Ce qu'il lit part chez son éditeur. Adresse à lui donner : <code>{esc(address)}</code></p>
<ul class="items">{rows or '<li class="line">Aucun assistant possible pour l&#39;instant.</li>'}</ul>
<h2 style="margin: 18px 0 0; font-size: 17px">Les autres</h2><p style="margin: 0"><a href="/personnes">Les personnes à qui tu es lié, et ce que vous vous demandez ›</a></p><p style="margin: 0"><a href="/projets">Les groupes que tu partages ›</a></p>
<h2 style="margin: 18px 0 0; font-size: 17px">yah</h2><p style="margin: 0"><a href="/reglages">Notifications, pause et réglages ›</a></p>""" if has_space else '<p style="margin: 0"><a href="/groupes">Tes groupes ›</a></p>'
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="/icon-192.png">
<title>Ton compte · yah</title><meta name="theme-color" content="#101011"><style>{CSS}</style></head><body>
{bar("", name) if has_space else guest_bar(name)}
<main class="narrow" style="gap: 10px"><h1>Ton compte</h1>
{own}
{mail_section(mail)}
<h2 style="margin: 18px 0 0; font-size: 17px">Tes connexions</h2><div class="actions"><form method="post" action="/sortir"><button class="btn" type="submit">Se déconnecter</button></form>
<form method="post" action="/compte/sortir-partout"><button class="btn" type="submit">Se déconnecter partout</button></form></div></main></body></html>"""
