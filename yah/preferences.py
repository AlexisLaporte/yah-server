"""Les règles que la personne choisit, sur la page « Réglages » : quand une tâche revient, de quelle couleur elle est, quand
une session est dite au repos, quand l'écran s'arrête. Elles valent pour toutes les machines et changent sans livraison.

`preferences` garde chaque version, avec son auteur. Celle en vigueur est tenue en mémoire, par espace (`current`), pour que chaque lecture
ne la redemande pas : lue au démarrage, à chaque écriture, et à chaque passage de l'horloge (recall.py).

Ce qui ouvre une machine (montrer son écran, ses conversations) n'est pas ici : seule la machine le règle.
"""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .auth import Author
from .space import here

Urgency = Literal["high", "medium", "low"]


class Rules(BaseModel):
    """Les valeurs de départ sont celles d'un yah neuf. Une ancienne version sans un champ prend sa valeur de départ."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    # Sans rappel, une tâche revient, et se colore, ce nombre de jours avant son échéance.
    noticeDays: int = Field(3, ge=0, le=60)
    # L'heure des rappels.
    morning: int = Field(8, ge=0, le=23)
    # La couleur d'une tâche à faire maintenant : son jour est venu, ou elle n'a pas de date.
    p1Reached: Urgency = "high"
    p1Undated: Urgency = "high"
    p2Reached: Urgency = "medium"
    p2Undated: Urgency = "medium"
    # Ce qui est rouge quelle que soit la priorité.
    redStarred: bool = True
    redBlocking: bool = True
    redDue: bool = True
    # Une session est dite « au repos depuis » après ces minutes.
    restMinutes: int = Field(10, ge=1, le=1440)
    # Une info entre sessions ouvre un tour chez qui la reçoit ; sinon, elle attend son prochain tour.
    infoWakes: bool = False
    # Une session au repos avec du travail à faire maintenant est relancée (nudges.py) : à la personne de le vouloir.
    nudges: bool = False
    # L'écran en direct s'arrête seul après ces minutes.
    screenMinutes: int = Field(30, ge=1, le=60)


class Known(BaseModel):
    version: int
    rules: Rules


START = Known(version=0, rules=Rules())


def known() -> Known:
    return here().preferences or START


def current() -> Rules:
    return known().rules


def latest(conn) -> Known:
    row = conn.execute("SELECT version, rules FROM preferences ORDER BY version DESC LIMIT 1").fetchone()
    return Known(version=row["version"], rules=Rules(**row["rules"])) if row else START


def load(conn) -> bool:
    """Relit la version en vigueur ; rend si elle a changé."""
    before, here().preferences = known(), latest(conn)
    return before.version != known().version


def write(conn, wished: Rules, author: Author, expected: int) -> None:
    """Dans une transaction qui tient le verrou des gestes (moves.begin) ; à relire (`load`) une fois validée. Les tâches ouvertes prennent un nouveau repère : leur couleur
    et leur jour de retour en dépendent, et chaque poste les relit."""
    found = latest(conn)
    if found.version != expected:
        raise HTTPException(409, "les réglages ont changé depuis l'ouverture de la page")
    if found.rules == wished:
        return
    conn.execute("""INSERT INTO preferences (version, rules, author_machine, author_role, author_session, author_surface)
                    VALUES (%s, %s::jsonb, %s, %s, %s, %s)""",
                 (found.version + 1, wished.model_dump_json(), author.machine, author.role, author.session, author.surface))
    conn.execute("UPDATE threads SET seq = nextval('yah_seq') WHERE status = 'ouverte'")


def history(conn, most: int = 10) -> list[dict]:
    """Les dernières versions, la plus récente d'abord : qui, quand, et ce qu'elle a changé, [(champ, avant, après)]."""
    rows = conn.execute("SELECT * FROM preferences ORDER BY version DESC LIMIT %s", (most + 1,)).fetchall()
    found = []
    for at, row in enumerate(rows[:most]):
        old = Rules(**rows[at + 1]["rules"]) if at + 1 < len(rows) else Rules()
        new = Rules(**row["rules"])
        found.append({"version": row["version"], "who": row["author_role"] or row["author_machine"], "at": row["at"],
                      "changes": [(name, getattr(old, name), getattr(new, name)) for name in Rules.model_fields
                                  if getattr(old, name) != getattr(new, name)]})
    return found
