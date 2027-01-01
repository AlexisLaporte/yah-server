"""Un groupe pour l'application : le lire et le changer, chaque changement rendant le groupe tel qu'il est après lui. Réservée à la personne, comme toute l'API du
site (site.py) ; ce qu'il montre et ce qui est permis : yah/groups.py. Ses agents : `/api/team` ; ses tâches : `/api/tasks?group=` ; les places de ses
membres : `/api/membres`, une page du service (members_page.py)."""
from collections.abc import Callable

from fastapi import APIRouter, Request
from pydantic import Field

from .. import groups
from .agent_api import MOVED, WRITES, CardText, Given
from .edit import Person
from .manage import signed, speaking
from .site import Reader

router = APIRouter()


@router.get("/api/groups/{name}")
def one(name: str, request: Request, person: Reader) -> groups.Group:
    with request.app.state.pool.connection() as conn:
        return groups.shown(conn, name)


def act(request: Request, person: Person, name: str, change: Callable[..., None], *given) -> groups.Group:
    with request.app.state.pool.connection() as conn, conn.transaction():
        change(conn, *given)
    request.app.state.marks.advance(*MOVED)
    return one(name, request, person)


class NewGroup(Given):
    name: str = Field(min_length=1)
    folder: str | None = None


class Foldered(Given):
    """Sans dossier : None."""
    folder: str | None
    version: int


class Painted(Given):
    color: str | None


class Archived(Given):
    # `archive.stamp`, tel que la page l'a montré.
    stamp: str


class Reopened(Given):
    # Ses agents archivés à rouvrir avec lui, par leur nom.
    roles: list[str] = Field(default=[], max_length=200)
    version: int


@router.post("/api/groups", status_code=201, **WRITES)
def create(given: NewGroup, request: Request, person: Reader) -> groups.Group:
    return act(request, person, given.name, groups.create, signed(person), given.name, given.folder or None)


@router.post("/api/groups/{name}/text/{kind}", **WRITES)
def write(name: str, kind: groups.Kind, given: CardText, request: Request, person: Reader) -> groups.Group:
    return act(request, person, name, groups.write, signed(person), name, kind, given.text.replace("\r\n", "\n"), given.version)


@router.post("/api/groups/{name}/folder", **WRITES)
def move(name: str, given: Foldered, request: Request, person: Reader) -> groups.Group:
    return act(request, person, name, groups.move, signed(person), name, given.folder or None, given.version)


@router.post("/api/groups/{name}/color", **WRITES)
def paint(name: str, given: Painted, request: Request, person: Reader) -> groups.Group:
    return act(request, person, name, groups.paint, signed(person), name, given.color)


@router.post("/api/groups/{name}/archive", **WRITES)
def archive(name: str, given: Archived, request: Request, person: Reader) -> groups.Group:
    return act(request, person, name, groups.archive, signed(person), speaking(person), name, given.stamp)


@router.post("/api/groups/{name}/reopen", **WRITES)
def reopen(name: str, given: Reopened, request: Request, person: Reader) -> groups.Group:
    return act(request, person, name, groups.reopen, signed(person), name, given.version, given.roles)
