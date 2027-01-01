"""Le site de la personne : l'application (site/, construite dans yah/static/app) et l'API qu'elle seule appelle.

`/api/…` n'admet que la personne reconnue par l'entrée, jamais un jeton de machine ; une écriture ne vient que d'une page
de yah (same_origin). Les pages qui n'y sont pas encore passées sont rendues par ui*.py."""
import re
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import actors, awaiting, gestures, live, openings, settings, site, threads
from .. import flow as circulation
from ..auth import served
from ..rules import PERSON, Refused
from .edit import Person, person_of, respond, same_origin
from .shell import APP, shell
from .manage import speaking, subject_of

router = APIRouter()
ASSET = re.compile(r"[A-Za-z0-9_-]+\.(js|css)")
KINDS = {"js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8"}


def reader(request: Request, response: Response) -> Person:
    """La personne, pour l'API : une connexion expirée se dit (401) au lieu de mener à la page d'entrée."""
    response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
    try:
        return person_of(request)
    except HTTPException as error:
        if error.status_code == 303:
            raise HTTPException(401, "connexion expirée")
        raise


Reader = Annotated[Person, Depends(reader)]


# ---------- L'application ----------

@router.get("/equipe", response_class=HTMLResponse)
@router.get("/equipe/{role}", response_class=HTMLResponse)
@router.get("/conversation/{role}", response_class=HTMLResponse)
@router.get("/ecran/{sid}", response_class=HTMLResponse)
def app_page(person: Person = Depends(person_of)) -> HTMLResponse:
    return respond(shell())


@router.get("/taches/{number}", response_class=HTMLResponse)
@router.get("/groupe", response_class=HTMLResponse)
@router.get("/groupe/{group}", response_class=HTMLResponse)
def new_page(person: Person = Depends(person_of)) -> HTMLResponse:
    if not settings.has_screens():
        raise HTTPException(404, "aucune page à cette adresse")
    return respond(shell())


@router.get("/equipe/{role}/fiche", response_class=HTMLResponse)
@router.get("/groupe/{group}/agent", response_class=HTMLResponse)
def suite_page(person: Person = Depends(person_of)) -> HTMLResponse:
    if not settings.has_screens_suite():
        raise HTTPException(404, "aucune page à cette adresse")
    return respond(shell())


@router.get("/recherche", response_class=HTMLResponse)
def end_page(person: Person = Depends(person_of)) -> HTMLResponse:
    if not settings.has_screens_end():
        raise HTTPException(404, "aucune page à cette adresse")
    return respond(shell())


@router.get("/app/assets/{name}", dependencies=[Depends(served)])
def asset(name: str) -> Response:
    """Un nom porte l'empreinte de son contenu : il ne change jamais."""
    found = ASSET.fullmatch(name)
    if not found or not (APP / "assets" / name).is_file():
        raise HTTPException(404, "fichier inconnu")
    return Response((APP / "assets" / name).read_bytes(), media_type=KINDS[found[1]],
                    headers={"Cache-Control": "private, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})


# ---------- Lire ----------

@router.get("/api/team")
def team(request: Request, person: Reader) -> site.Team:
    with request.app.state.pool.connection() as conn:
        return site.whole_team(conn, person.name).model_copy(update={"hasAccount": person.has_account, "waiting": person.waiting})


@router.get("/api/flow")
def flow(request: Request, person: Reader, days: Annotated[int, Query(ge=1, le=30)] = 7) -> circulation.Flow:
    """Ce qui circule entre les agents : des nombres, aucun texte."""
    with request.app.state.pool.connection() as conn:
        return circulation.flow(conn, days)


@router.get("/api/roles/{role}")
def role(role: str, request: Request, person: Reader) -> site.RolePage:
    with request.app.state.pool.connection() as conn:
        found = site.role_page(conn, role)
    if found is None:
        raise HTTPException(404, f"aucun agent « {role} »")
    return found


@router.get("/api/live", response_class=StreamingResponse)
async def changes(request: Request, person: Reader) -> StreamingResponse:
    return StreamingResponse(live.changes(request.app.state.marks, is_still=lambda: request.app.state.entry.still(request)), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/api/news/earlier")
def earlier(request: Request, person: Reader) -> list[awaiting.ToRead]:
    """Les messages qu'elle a déjà lus."""
    with request.app.state.pool.connection() as conn:
        return awaiting.earlier(conn)


# ---------- Écrire ----------

class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1)


class Answer(BaseModel):
    """Une des réponses proposées, ou un texte. `upTo` : le dernier message que la page montrait."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    choice: int | None = Field(default=None, ge=0)
    text: str | None = Field(default=None, min_length=1)
    upTo: int


class Written(site.Shown):
    id: int


@router.post("/api/roles/{role}/messages", status_code=201, dependencies=[Depends(same_origin)])
def write_to_role(role: str, message: Message, request: Request, person: Reader) -> Written:
    """Ce qu'elle écrit à un rôle est une demande de plus : sa première ligne en est le sujet."""
    text = message.text.replace("\r\n", "\n")
    with request.app.state.pool.connection() as conn, conn.transaction():
        gestures.begin(conn)
        wish = gestures.Opening("demande", subject_of(text), text, actor=actors.role_of(conn, role)["name"])
        opened = gestures.open_thread(conn, speaking(person), wish)
    request.app.state.marks.advance("threads")
    return Written(id=opened["id"])


@router.post("/api/roles/{role}/open", status_code=201, dependencies=[Depends(same_origin)])
def open_role(role: str, request: Request, person: Reader) -> Written:
    """Elle demande à sa machine d'ouvrir ce rôle, sans rien lui écrire."""
    with request.app.state.pool.connection() as conn, conn.transaction():
        asked = openings.ask(conn, role, person.sub)
    request.app.state.marks.advance("openings")
    return Written(id=asked["id"])


@router.post("/api/demands/{number}/answer", dependencies=[Depends(same_origin)])
def answer(number: int, given: Answer, request: Request, person: Reader) -> Written:
    """Sa réponse à une demande qu'elle porte la clôt."""
    if (given.choice is None) == (given.text is None):
        raise Refused("une réponse proposée, ou un texte")
    who = speaking(person)
    with request.app.state.pool.connection() as conn, conn.transaction():
        gestures.begin(conn)
        row = threads.one(conn, number)
        if row["assignee_key"] != PERSON:
            raise HTTPException(409, f"la demande {row['id']} n'attend pas ta réponse")
        if given.choice is None:
            gestures.close(conn, who, row["id"], "faite", given.text.replace("\r\n", "\n"), row["version"], given.upTo)
        else:
            gestures.write(conn, who, row["id"], None, given.choice, given.upTo)
        gestures.read(conn, who, row["id"], given.upTo)
    request.app.state.marks.advance("threads")
    return Written(id=row["id"])


@router.post("/api/demands/{number}/resume", dependencies=[Depends(same_origin)])
def resume(number: int, request: Request, person: Reader) -> Written:
    """Elle relance l'agent qui porte cette tâche."""
    return done(request, person, number, awaiting.resume)


class ReadTo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    upTo: int


@router.post("/api/demands/{number}/done", dependencies=[Depends(same_origin)])
def finish(number: int, given: ReadTo, request: Request, person: Reader) -> Written:
    """« C'est fait », sans rien écrire."""
    return done(request, person, number, lambda conn, who, one: awaiting.finish(conn, who, one, given.upTo))


@router.post("/api/demands/{number}/undo", dependencies=[Depends(same_origin)])
def undo(number: int, request: Request, person: Reader) -> Written:
    """Elle revient sur son « C'est fait »."""
    return done(request, person, number, awaiting.undo)


@router.post("/api/news/read", dependencies=[Depends(same_origin)])
def read_news(given: ReadTo, request: Request, person: Reader) -> Written:
    """« Tout marquer lu » : ce que la page montrait."""
    return done(request, person, given.upTo, awaiting.read_all)


def done(request: Request, person: Person, number: int, gesture: Callable[..., None]) -> Written:
    with request.app.state.pool.connection() as conn, conn.transaction():
        gestures.begin(conn)
        gesture(conn, speaking(person), number)
    request.app.state.marks.advance("threads")
    return Written(id=number)
