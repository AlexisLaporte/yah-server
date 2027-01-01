"""Le direct : le site apprend que quelque chose a changé, sans le contenu, et relit alors ce qu'il montre par l'API.

Un flux par page ouverte, tiré des repères (marks.py). Il se ferme de lui-même après LIFE_S : la page se reconnecte, et
l'entrée revérifie alors qui est là."""
import json
import time
from collections.abc import AsyncIterator, Callable

import anyio

from .marks import Marks

WATCHED = ("sessions", "threads", "actors", "projects", "openings")
EVERY_S, BEAT_S, LIFE_S = 2.0, 25.0, 600.0


async def changes(marks: Marks, every: float = EVERY_S, life: float = LIFE_S, clock: Callable[[], float] = time.monotonic,
                  is_still: Callable[[], bool] = lambda: True) -> AsyncIterator[str]:
    """Des évènements SSE : ce qui a bougé depuis le précédent ; un commentaire quand rien ne bouge, pour que la
    connexion ne soit pas coupée. `is_still` : la personne est-elle encore connectée ? Demandé avant de dire quoi que ce soit."""
    def read() -> dict[str, int]:
        return {name: marks.get(name) for name in WATCHED}
    seen = await anyio.to_thread.run_sync(read)
    started = said = clock()
    yield "retry: 3000\n\n"
    while clock() - started < life:
        await anyio.sleep(every)
        now = await anyio.to_thread.run_sync(read)
        moved = [name for name in WATCHED if now[name] != seen[name]]
        if (moved or clock() - said >= BEAT_S) and not await anyio.to_thread.run_sync(is_still):
            return
        if moved:
            seen, said = now, clock()
            yield f"data: {json.dumps(moved)}\n\n"
        elif clock() - said >= BEAT_S:
            said = clock()
            yield ": là\n\n"
