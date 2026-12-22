"""Les modèles de rôle : ce qui revient d'un projet à l'autre (coo, cto, infra, ship, ui), en un fichier chacun.

Ils servent seulement d'inspiration à qui écrit ou complète une fiche :
aucune fiche n'y est reliée, aucune session ne les reçoit d'office. Ils vivent dans le dépôt et se changent
par un commit.
"""
from functools import cache
from importlib.resources import files

LINE = "Rôle : "


@cache
def models() -> tuple[dict, ...]:
    """[{name, line, body}] par nom ; `line` est leur phrase « Rôle : … »."""
    found = []
    for one in sorted(files(__name__).iterdir(), key=lambda entry: entry.name):
        if not one.name.endswith(".md"):
            continue
        body = one.read_text(encoding="utf-8").strip()
        line = next((row.removeprefix(LINE) for row in body.splitlines() if row.startswith(LINE)), None)
        if line is None:
            raise RuntimeError(f"modèle de rôle {one.name} : une ligne « {LINE}… » attendue")
        found.append({"name": one.name.removesuffix(".md"), "line": line, "body": body})
    return tuple(found)


def model_for(role: str) -> dict | None:
    """Le modèle du poste d'un rôle, d'après le dernier mot de son nom : « jardin ship » → ship."""
    post = role.split()[-1].lower() if role.split() else ""
    return next((one for one in models() if one["name"] == post), None)
