"""La page « À faire » et son API : les seules routes ouvertes à un membre (entry.py) ; toutes les autres pages le refusent."""
import datetime
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import settings, todos
from ..todos import Who
from .edit import Person, person_of, respond, same_origin
from .shell import shell

router = APIRouter()


def anyone(request: Request) -> Who:
    known = request.app.state.entry.anyone(request)
    return Who(known.key, known.name, known.sub)


def caller(request: Request, response: Response) -> Who:
    """Pour l'API : une connexion expirée se dit (401) au lieu de mener à la page d'entrée."""
    response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
    try:
        return anyone(request)
    except HTTPException as error:
        if error.status_code == 303:
            raise HTTPException(401, "connexion expirée") from None
        raise


Me = Annotated[Who, Depends(caller)]


@router.get("/a-faire", response_class=HTMLResponse)
def page(_: Who = Depends(anyone)) -> HTMLResponse:
    return respond(shell())


@router.get("/a-faire/{number}", response_class=HTMLResponse)
def page_with_a_task(number: int, _: Person = Depends(person_of)) -> HTMLResponse:
    """La tâche est à la personne de l'espace : un membre n'a que sa liste."""
    if not settings.has_screens_suite():
        raise HTTPException(404, "aucune page à cette adresse")
    return respond(shell())


def everything(request: Request, me: Who) -> todos.Todos:
    with request.app.state.pool.connection() as conn:
        found = todos.everything(conn, me, request.app.state.entry.people())
    return found.model_copy(update={"hasProjects": request.app.state.share is not None})


@router.get("/api/todos")
def read_all(request: Request, me: Me) -> todos.Todos:
    return everything(request, me)


class Given(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class New(Given):
    title: str = Field(min_length=1)
    text: str | None = Field(default=None, min_length=1)
    # Une personne, ou « session ».
    to: str
    due: datetime.date | None = None


class Text(Given):
    text: str = Field(min_length=1)


class Due(Given):
    due: datetime.date | None


class Closing(Given):
    status: Literal["faite", "abandonnee"]
    text: str | None = Field(default=None, min_length=1)


class Sending(Given):
    role: str = Field(min_length=1)
    text: str = Field(min_length=1)


class Reading(Given):
    upTo: int


def act(request: Request, me: Who, gesture: Callable[..., object], *given) -> todos.Todos:
    """Un geste, puis la liste telle qu'elle est après lui."""
    with request.app.state.pool.connection() as conn, conn.transaction():
        todos.begin(conn)
        gesture(conn, me, *given)
    return everything(request, me)


WRITES = {"dependencies": [Depends(same_origin)]}


@router.post("/api/todos", status_code=201, **WRITES)
def add(new: New, request: Request, me: Me) -> todos.Todos:
    return act(request, me, todos.add, request.app.state.entry.people(), new.title, new.text, None if new.to == "session" else new.to, new.due)


@router.post("/api/todos/{number}/messages", **WRITES)
def write(number: int, given: Text, request: Request, me: Me) -> todos.Todos:
    return act(request, me, todos.write, number, given.text)


@router.post("/api/todos/{number}/due", **WRITES)
def set_due(number: int, given: Due, request: Request, me: Me) -> todos.Todos:
    return act(request, me, todos.set_due, number, given.due)


@router.post("/api/todos/{number}/close", **WRITES)
def close(number: int, given: Closing, request: Request, me: Me) -> todos.Todos:
    return act(request, me, todos.close, number, given.status, given.text)


@router.post("/api/todos/{number}/reopen", **WRITES)
def reopen(number: int, request: Request, me: Me) -> todos.Todos:
    return act(request, me, todos.reopen, number)


@router.post("/api/todos/{number}/take", **WRITES)
def take(number: int, request: Request, me: Me) -> todos.Todos:
    return act(request, me, todos.take, number)


@router.post("/api/todos/{number}/read", **WRITES)
def read(number: int, given: Reading, request: Request, me: Me) -> todos.Todos:
    return act(request, me, todos.read, number, given.upTo)


@router.post("/api/todos/{number}/send", **WRITES)
def send(number: int, given: Sending, request: Request, me: Me) -> todos.Todos:
    after = act(request, me, lambda conn, me: todos.send(conn, me, request.app.state.entry.people(), number, given.role, given.text))
    request.app.state.marks.advance("threads")
    return after
