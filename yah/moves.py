"""Les écritures élémentaires d'un fil, dont les gestes sont faits (gestures.py, steps.py, recall.py) : un message, un participant,
un repère, un rang dans une file. Aucune ne vérifie qui a le droit : c'est au geste de le faire."""
from dataclasses import dataclass
from itertools import takewhile

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from .locks import lock
from .ranking import slot
from .rules import PERSON
from .threads import IN_QUEUE, UNOPENED

LOCK = "threads"


@dataclass(frozen=True)
class Speaker:
    """Qui fait le geste : un rôle actif, ou la personne par la page, le bandeau ou l'invite d'un poste."""
    key: str | None
    channel: str
    machine: str | None
    session: str | None
    # Le rôle de la session où la personne tape à l'invite.
    at_role: str | None = None

    @property
    def is_person(self) -> bool:
        return self.key == PERSON


def begin(conn) -> None:
    lock(conn, LOCK)


# Une phrase de yah sur qui suit la demande, avec un nom ou un groupe : qui n'a que cette tâche ne la lit pas (humans.texts).
CREW = {"crew": True}


def say(conn, thread_id: int, who: Speaker, kind: str, text: str | None = None, choice: int | None = None,
        detail: dict | None = None, number: int | None = None, joins: bool = True) -> int:
    """Ajoute un message ou un geste au fil ; qui le fait en devient participant, sauf `joins` faux."""
    row = conn.execute(
        """INSERT INTO thread_messages (id, thread_id, kind, author_key, channel, machine, session, text, choice, detail)
           VALUES (coalesce(%s, nextval('yah_seq')), %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (number, thread_id, kind, who.key, who.channel, who.machine, who.session, text, choice,
         None if detail is None else Jsonb(detail))).fetchone()
    # Qui arrive dans un fil en écrivant a lu ce qui précède ; un participant garde ce qu'il n'a pas lu.
    if joins and who.key is not None:
        join(conn, thread_id, who.key, row["id"])
    return row["id"]


def join(conn, thread_id: int, actor_key: str, up_to: int) -> None:
    conn.execute("INSERT INTO thread_reads (thread_id, actor_key, message_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                 (thread_id, actor_key, up_to))


def tell_awaited(conn, thread_id: int) -> None:
    """La demande que celle-ci attend prend un nouveau repère : son en-tête dit combien elle en bloque."""
    conn.execute("UPDATE threads SET seq = nextval('yah_seq') WHERE status = 'ouverte' AND id = (SELECT starts_after FROM threads WHERE id = %s)", (thread_id,))


def touch(conn, thread_id: int, sets: str = "", params: tuple = (), is_new_version: bool = False) -> None:
    """Un nouveau repère, aussi pour la demande dont il est une étape : son en-tête la montre. Un geste qui change l'état
    du fil lui donne aussi une nouvelle version."""
    version = ", version = version + 1" if is_new_version else ""
    if "starts_after" in sets:
        tell_awaited(conn, thread_id)
    conn.execute(f"UPDATE threads SET seq = nextval('yah_seq'), changed_at = now(){version}{sets and ', ' + sets} WHERE id = %s",
                 (*params, thread_id))
    if "starts_after" in sets:
        tell_awaited(conn, thread_id)
    conn.execute("UPDATE threads SET seq = nextval('yah_seq') WHERE id = (SELECT part_of FROM threads WHERE id = %s)", (thread_id,))


def place(conn, actor_key: str, queue: str, number: int, after: int | None, is_last: bool, starred: bool = False) -> int:
    """Le rang du fil dans la file de cet acteur : à la fin, ou après le fil `after` (None : en tête). Les
    demandes étoilées passent devant : un rang ne classe un fil que parmi celles de sa sorte."""
    queued = conn.execute("""SELECT id, rank, starred FROM threads WHERE assignee_key = %s AND queue = %s AND id <> %s
                             ORDER BY rank, id""", (actor_key, queue, number)).fetchall()
    others = [row for row in queued if row["starred"] == starred]
    if is_last:
        at = len(others)
    elif after is None:
        at = 0
    elif any(row["id"] == after and row["starred"] != starred for row in queued):
        at = len(others) if starred else 0
    else:
        at = next((i for i, row in enumerate(others, 1) if row["id"] == after), None)
        if at is None:
            raise HTTPException(422, f"after : {after} n'est pas une autre demande de cette file")
    rank, moved = slot([row["rank"] for row in others], at)
    for row, new in zip(others, moved or []):
        touch(conn, row["id"], "rank = %s", (new,))
    return rank


def is_pressing(row: dict) -> bool:
    return row["blocking"] or row["priority"] == "P1"


def arrival(conn, actor_key: str, number: int, pressing: bool, starred: bool = False) -> tuple[str | None, int | None]:
    """La file et le rang d'une demande qui arrive chez cet acteur : en « maintenant », au bout. Une P1 ou une
    bloquante (`pressing`) passe devant les autres, mais derrière la demande en cours, celles de la personne
    (étoile) et les pressantes déjà en tête. La personne n'a pas de files."""
    if actor_key == PERSON:
        return None, None
    after = None
    if pressing and not starred:
        queued = conn.execute(f"""SELECT t.id, t.starred, t.priority, t.blocking, {UNOPENED} AS unopened FROM threads t
                                  WHERE t.assignee_key = %s AND t.queue = 'now' AND t.id <> %s ORDER BY {IN_QUEUE}""",
                              (actor_key, number)).fetchall()
        current = next((at for at, row in enumerate(queued, 1) if not row["unopened"]), 0)
        ahead = [*queued[:current], *takewhile(lambda row: row["starred"] or is_pressing(row), queued[current:])]
        after = ahead[-1]["id"] if ahead else None
    return "now", place(conn, actor_key, "now", number, after, not pressing or starred, starred)
