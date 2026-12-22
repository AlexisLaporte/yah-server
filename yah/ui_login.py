"""La page de connexion (entrée par mot de passe, entry.py)."""
from .ui import CSS, esc


def login_page(target: str, note: str = "") -> str:
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Connexion · yah</title><meta name="theme-color" content="#101011"><style>{CSS}</style></head><body>
<header class="bar"><span class="brand">yah</span></header>
<main class="narrow"><h1>Connexion</h1>{note}
<form class="stack" method="post" action="/entrer"><input type="hidden" name="vers" value="{esc(target)}">
<label class="stack" style="gap: 4px"><b>Mot de passe</b>
<input class="field" type="password" name="password" autocomplete="current-password" required autofocus></label>
<div class="actions"><button class="btn primary" type="submit">Se connecter</button></div></form></main></body></html>"""
