"""Les tâches pour l'application : lire (`/api/tasks`, `/api/tasks/{n}`) et faire un geste, qui rend la tâche telle qu'elle est après lui.
Réservée à la personne, comme toute l'API du site (site.py) ; ce que montrent les listes et ce qui est permis : yah/tasks.py."""
import datetime
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import actors, awaiting, gestures, tasks
from ..history import CURSOR, Wanted
from .edit import Person, same_origin
from .manage import speaking
from .site import Reader

router = APIRouter()
WRITES = {"dependencies": [Depends(same_origin)]}
SHOWN, MOST, MAX_QUERY = 40, 100, 200


class Given(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewTask(Given):
    """À un agent (`role`), à une personne de `group` (`human`), ou aux deux : l'agent commence alors, et la personne la clôt."""
    subject: str = Field(min_length=1)
    text: str | None = Field(default=None, min_length=1)
    role: str | None = Field(default=None, min_length=1)
    human: str | None = Field(default=None, min_length=1)
    group: str | None = Field(default=None, min_length=1)


def lines(text: str | None) -> str | None:
    return text and text.replace("\r\n", "\n")


@router.get("/api/tasks")
def listed(request: Request, person: Reader, which: tasks.Which = "open", group: str | None = None, role: str | None = None,
           q: Annotated[str, Query(max_length=MAX_QUERY)] = "", after: Annotated[str | None, Query(pattern=CURSOR)] = None,
           limit: Annotated[int, Query(ge=1, le=MOST)] = SHOWN, status: Literal["faite", "abandonnee"] | None = None,
           family: Literal["roles", "person", "self"] | None = None, infos: bool = False) -> tasks.TaskPage:
    """`open` : ce que portent les agents ; `mine` : ce qu'elle porte ; `closed` : ce qui est fini, par pages (`after`, `limit`). `role` : celles qu'il porte, ou, finies,
    où il a pris part. Finies seulement : `status`, `family` (entre agents, avec elle, ou ce qu'un agent s'est donné), et `infos`, pour y mêler les infos."""
    with request.app.state.pool.connection() as conn:
        role_key = None if role is None else actors.role_of(conn, role)["name_key"]
        if which == "closed":
            return tasks.closed(conn, Wanted(q=q.strip(), group=group, actor=role_key, status=status, family=family, is_task=not infos), after, limit)
        return tasks.opened(conn, which, group, role_key, q.strip())


@router.get("/api/tasks/{number}")
def one(number: int, request: Request, person: Reader) -> tasks.WholeTask:
    with request.app.state.pool.connection() as conn:
        return tasks.whole(conn, number)


@router.post("/api/tasks", status_code=201, **WRITES)
def create(given: NewTask, request: Request, person: Reader) -> tasks.WholeTask:
    who = speaking(person)
    with request.app.state.pool.connection() as conn, conn.transaction():
        gestures.begin(conn)
        number = tasks.create(conn, who, given.subject, lines(given.text), given.role, given.human, given.group)
    request.app.state.marks.advance("threads")
    return one(number, request, person)


def act(request: Request, person: Person, number: int, gesture: Callable[..., object], *given, up_to: int | None = None) -> tasks.WholeTask:
    """`up_to` : ce que la page montrait est lu ; ce qui est arrivé depuis ne l'est pas."""
    who = speaking(person)
    with request.app.state.pool.connection() as conn, conn.transaction():
        gestures.begin(conn)
        gesture(conn, who, number, *given)
        if up_to is not None:
            gestures.read(conn, who, number, up_to)
    request.app.state.marks.advance("threads")
    return one(number, request, person)


class Seen(Given):
    upTo: int


class Finished(Seen):
    text: str | None = Field(default=None, min_length=1)


class PutOff(Seen):
    # Un jour à venir ; sans jour, elle revient maintenant.
    until: datetime.date | None


class Answered(Finished):
    """Une des réponses proposées, par son rang, ou un texte, ou les deux."""
    choice: int | None = Field(default=None, ge=0)


class Writing(Seen):
    text: str = Field(min_length=1)


class Message(Writing):
    # À qui, parmi ceux qui la suivent ; absent : à tous.
    to: list[str] | None = Field(default=None, min_length=1, max_length=20)


class Starred(Given):
    on: bool


class When(Given):
    """Où elle est, et toutes ses dates : ce qui n'y est pas est retiré."""
    when: tasks.Column
    due: datetime.date | None = None
    reminders: list[datetime.date] = Field(default=[], max_length=20)
    priority: tasks.Priority | None = None
    version: int


class NewStep(Given):
    subject: str = Field(min_length=1)
    role: str = Field(min_length=1)
    text: str | None = Field(default=None, min_length=1)


class Assigned(Given):
    role: str = Field(min_length=1)
    text: str | None = Field(default=None, min_length=1)
    version: int


class Delegated(Finished):
    role: str = Field(min_length=1)


@router.post("/api/tasks/{number}/answer", **WRITES)
def answer(number: int, given: Answered, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.answer, lines(given.text), given.choice, given.upTo, up_to=given.upTo)


@router.post("/api/tasks/{number}/messages", **WRITES)
def message(number: int, given: Message, request: Request, person: Reader) -> tasks.WholeTask:
    """Un mot de plus : elle reste ouverte."""
    return act(request, person, number, gestures.write, lines(given.text), None, None, given.to, up_to=given.upTo)


@router.post("/api/tasks/{number}/done", **WRITES)
def done(number: int, given: Finished, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.finish, lines(given.text), given.upTo, up_to=given.upTo)


@router.post("/api/tasks/{number}/hand-over", **WRITES)
def hand_over(number: int, given: Finished, request: Request, person: Reader) -> tasks.WholeTask:
    """« Non, fais-le toi » : l'agent qui la lui confiait la porte seul."""
    return act(request, person, number, tasks.hand_over, lines(given.text), given.upTo, up_to=given.upTo)


@router.post("/api/tasks/{number}/delegate", **WRITES)
def delegate(number: int, given: Delegated, request: Request, person: Reader) -> tasks.WholeTask:
    """Confiée à un agent, elle en répond toujours : il la fait, la clôt, et lui rend le tour s'il a besoin d'elle."""
    return act(request, person, number, tasks.delegate, given.role, lines(given.text), given.upTo, up_to=given.upTo)


@router.post("/api/tasks/{number}/put-off", **WRITES)
def put_off(number: int, given: PutOff, request: Request, person: Reader) -> tasks.WholeTask:
    """Vue, et rien à faire avant ce jour : elle ne l'attend plus, et revient ce matin-là."""
    return act(request, person, number, gestures.put_off, given.until, given.upTo, up_to=given.upTo)


@router.post("/api/tasks/{number}/undo", **WRITES)
def undo(number: int, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, awaiting.undo)


@router.post("/api/tasks/{number}/close", **WRITES)
def close(number: int, given: Seen, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.close, given.upTo, up_to=given.upTo)


@router.post("/api/tasks/{number}/reopen", **WRITES)
def reopen(number: int, given: Writing, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.reopen, lines(given.text), given.upTo, up_to=given.upTo)


@router.post("/api/tasks/{number}/read", **WRITES)
def read(number: int, given: Seen, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, gestures.read, given.upTo)


@router.post("/api/tasks/{number}/resume", **WRITES)
def resume(number: int, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, awaiting.resume)


@router.post("/api/tasks/{number}/star", **WRITES)
def star(number: int, given: Starred, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.star, given.on)


@router.post("/api/tasks/{number}/when", **WRITES)
def when(number: int, given: When, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.arrange, given.when, given.due, given.reminders, given.priority, given.version)


@router.post("/api/tasks/{number}/steps", status_code=201, **WRITES)
def add_step(number: int, given: NewStep, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.add_step, given.subject, given.role, lines(given.text))


@router.post("/api/tasks/{number}/assign", **WRITES)
def assign(number: int, given: Assigned, request: Request, person: Reader) -> tasks.WholeTask:
    return act(request, person, number, tasks.assign, given.role, lines(given.text), given.version)
