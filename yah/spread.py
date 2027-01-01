"""Une demande à toute une équipe (docs/modele.md, « Les étapes ») : en un geste de son chef, une étape par rôle, dont `at_once` seulement avancent à la
fois. Les autres attendent leur tour en « plus tard » ; steps.settle fait démarrer la suivante dès qu'une se clôt."""
from dataclasses import replace

from fastapi import HTTPException

from . import actors, gestures, teams
from .moves import Speaker

MOST_AT_ONCE = 20
WAITS = "toutes ses étapes"


def open_spread(conn, who: Speaker, team: str, wish: gestures.Opening, at_once: int) -> tuple[dict, list[dict]]:
    """(l'ensemble, que porte le chef, et les étapes dans l'ordre où elles démarrent). `wish` : ce que chaque rôle reçoit."""
    found = teams.named(conn, team)
    if found["lead_key"] != who.key:
        raise HTTPException(403, f"l'équipe « {found['name']} » est dirigée par « {found['lead']} » : lui seul confie une demande à toute l'équipe ; écris-lui la tienne")
    if found["is_craft"]:
        raise HTTPException(422, f"« {found['name']} » est une équipe de métier : c'est la mission de chaque rôle qui lui dit quoi faire")
    members = [row["name"] for row in actors.chart(conn).under.get(who.key, [])]
    if not members:
        raise HTTPException(422, f"l'équipe « {found['name']} » n'a encore aucun rôle")
    whole = gestures.open_thread(conn, who, replace(wish, actor=found["lead"], queue="later", waiting_for=WAITS, at_once=at_once))
    opened: list[dict] = []
    for name in members:
        first = opened[len(opened) - at_once]["id"] if len(opened) >= at_once else None
        # La clé du sujet reste à l'ensemble : elle suffit à refuser un second envoi.
        opened.append(gestures.open_thread(conn, who, replace(wish, actor=name, about=None, part_of=whole["id"], starts_after=first)))
    return whole, opened
