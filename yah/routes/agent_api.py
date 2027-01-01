"""La fiche d'un agent pour l'application : lire et changer, chaque changement rendant l'agent tel qu'il est après lui. Réservée à la personne, comme toute l'API du
site (site.py) ; ce qu'il montre et ce qui est permis : yah/agents.py. Son état et ses sessions : `/api/team` et `/api/roles/{rôle}`."""
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import agents
from ..models import models
from ..rules import RECENT
from .edit import Person, same_origin
from .manage import signed, speaking
from .site import Reader

router = APIRouter()
WRITES = {"dependencies": [Depends(same_origin)]}
MOVED = ("documents", "actors", "projects", "threads", "sessions")


@router.get("/api/agents/choices")
def choices(request: Request, person: Reader) -> agents.Choices:
    """Les groupes et les équipes où ranger un agent."""
    with request.app.state.pool.connection() as conn:
        return agents.choices(conn)


@router.get("/api/models")
def every_model(person: Reader) -> list[agents.Model]:
    return [agents.Model(**one) for one in models()]


@router.get("/api/agents/{name}")
def one(name: str, request: Request, person: Reader) -> agents.Agent:
    with request.app.state.pool.connection() as conn:
        return agents.shown(conn, name)


@router.get("/api/agents/{name}/card/{version}")
def old_card(name: str, version: int, request: Request, person: Reader) -> agents.Card:
    with request.app.state.pool.connection() as conn:
        found = agents.card_at(conn, name, version)
    if found is None:
        raise HTTPException(404, f"pas de version {version} de la fiche de « {name} »")
    return found


def act(request: Request, person: Person, name: str, change: Callable[..., None], *given) -> agents.Agent:
    with request.app.state.pool.connection() as conn, conn.transaction():
        change(conn, *given)
    request.app.state.marks.advance(*MOVED)
    return one(name, request, person)


class Given(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewAgent(Given):
    """`group` : « _ » pour un rôle transverse. `under` : l'agent sous qui le placer, même s'il ne dirige encore personne ; sinon `team`."""
    name: str = Field(min_length=1)
    group: str = Field(min_length=1)
    team: str | None = None
    under: str | None = None


class CardText(BaseModel):
    """Le texte est gardé tel quel."""
    model_config = ConfigDict(extra="forbid")
    text: str
    version: int


class Placed(Given):
    """`under`, comme à la création : l'agent sous qui le placer ; sinon `team`."""
    group: str = Field(min_length=1)
    team: str | None
    helps: str | None
    version: int
    under: str | None = None


class Named(Given):
    name: str = Field(min_length=1)
    version: int


class Titled(Given):
    longName: str


class Hidden(Given):
    isPrivate: bool


class Led(Given):
    """L'équipe qu'il dirige : son nom, son chef ; ce qui manque ne change pas."""
    name: str = ""
    lead: str = ""


class Archived(Given):
    version: int


@router.post("/api/agents", status_code=201, **WRITES)
def create(given: NewAgent, request: Request, person: Reader) -> agents.Agent:
    return act(request, person, given.name, agents.create, signed(person), given.name, given.group, given.team, given.under)


@router.post("/api/agents/{name}/card", **WRITES)
def write(name: str, given: CardText, request: Request, person: Reader) -> agents.Agent:
    return act(request, person, name, agents.write, signed(person), name, given.text.replace("\r\n", "\n"), given.version)


@router.post("/api/agents/{name}/place", **WRITES)
def place(name: str, given: Placed, request: Request, person: Reader) -> agents.Agent:
    """Archivé, il est rouvert là."""
    return act(request, person, name, agents.place, signed(person), name, given.group, given.team, given.helps, given.version, given.under)


@router.post("/api/agents/{name}/name", **WRITES)
def rename(name: str, given: Named, request: Request, person: Reader) -> agents.Agent:
    return act(request, person, given.name, agents.rename, signed(person), name, given.name, given.version)


@router.post("/api/agents/{name}/long-name", **WRITES)
def entitle(name: str, given: Titled, request: Request, person: Reader) -> agents.Agent:
    return act(request, person, name, agents.entitle, name, given.longName)


@router.post("/api/agents/{name}/private", **WRITES)
def hide(name: str, given: Hidden, request: Request, person: Reader) -> agents.Agent:
    """Le montrer ouvre ce qu'il écrira à d'autres personnes : il faut avoir prouvé qui l'on est il y a peu."""
    if not given.isPrivate and not person.is_fresh:
        raise HTTPException(403, "reconnecte-toi avant de montrer ce rôle", RECENT)
    return act(request, person, name, agents.hide, name, given.isPrivate, request.app.state.outside)


@router.post("/api/agents/{name}/team", **WRITES)
def change_team(name: str, given: Led, request: Request, person: Reader) -> agents.Agent:
    return act(request, person, name, agents.change_team, signed(person), name, given.name, given.lead)


@router.post("/api/agents/{name}/archive", **WRITES)
def archive(name: str, given: Archived, request: Request, person: Reader) -> agents.Agent:
    return act(request, person, name, agents.archive, signed(person), speaking(person), name, given.version)
