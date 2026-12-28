"""Où en est chaque étape d'une demande, pour la personne : ce que fait la session de son porteur, sinon sa place dans ses files.
Lu par les pages (ui_steps.py) et par le site (site.py) ; mots et couleurs : docs/lexique.md."""
from typing import Literal, NamedTuple

from .team import role_state

Tone = Literal["done", "dropped", "working", "waiting", "idle"]


class Progress(NamedTuple):
    tone: Tone
    said: str


def by_name(team: dict) -> dict[str, dict]:
    return {role["role"]: role for group in team["groups"] for role in group["roles"]}


def of(step: dict, roles: dict[str, dict]) -> Progress:
    """`step` : une étape, telle que l'en-tête de son ensemble la donne."""
    if step["status"] != "ouverte":
        return Progress("done", "faite") if step["status"] == "faite" else Progress("dropped", "abandonnée")
    if step["startsAfter"]:
        return Progress("idle", f"attend n° {str(step['startsAfter'])[-3:]}")
    role = roles.get(step["assignee"])
    if role and role["now"] and role["now"]["id"] == step["id"]:
        state = role_state(role)
        if state in ("working", "waiting"):
            return Progress(state, {"working": "au travail", "waiting": "attend ta réponse"}[state])
        return Progress("idle", "en cours, session " + ("au repos" if state else "fermée"))
    if step["queue"] is None:
        return Progress("idle", "attend quelqu'un d'extérieur")
    return Progress("idle", "pas commencée" if step["isToRead"] or step["queue"] == "now" else "remise à plus tard")


def closed(steps: list[dict]) -> int:
    return sum(1 for step in steps if step["status"] != "ouverte")


def count(steps: list[dict]) -> str:
    """« 1 étape sur 3 finie »."""
    found = closed(steps)
    plural = "s" if found > 1 else ""
    return f"{found} étape{plural} sur {len(steps)} finie{plural}" if steps else ""
