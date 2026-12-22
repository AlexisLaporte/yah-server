"""La copie d'écran d'une session (yah/screens.py) : la page de la personne, et les deux routes par
lesquelles la machine de la session sait qu'on la regarde, puis envoie son écran. Aucune route ne rend une
copie à une machine : seule la page de la personne la montre."""
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import ui_screen
from ..auth import machine_of
from .edit import Person, person_of, respond
from .sessions import snapshots

router = APIRouter()
MAX_SCREEN = 64 * 1024
# Une page oubliée dans un onglet cesse de demander l'écran.
WATCH_MAX_S = 10 * 60


class Copy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=MAX_SCREEN)


def own(machine: str, me: str) -> None:
    if machine != me:
        raise HTTPException(403, f"ce jeton est celui de la machine « {me} », pas de « {machine} »")


@router.get("/machines/{machine}/screens")
def watched(machine: str, request: Request, me: str = Depends(machine_of)) -> dict:
    own(machine, me)
    return {"watched": request.app.state.screens.watched(machine)}


@router.put("/machines/{machine}/screens/{sid}", status_code=204)
def put(machine: str, sid: str, copy: Copy, request: Request, me: str = Depends(machine_of)) -> Response:
    own(machine, me)
    if not request.app.state.screens.put(sid, machine, copy.text):
        raise HTTPException(409, "personne ne regarde cette session : son écran n'est pas pris")
    return Response(status_code=204)


@router.get("/ecran/{sid}", response_class=HTMLResponse)
def show(sid: str, request: Request, depuis: int = 0, person: Person = Depends(person_of)) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        found = next(((machine, one) for machine in snapshots(conn) for one in machine["sessions"]
                      if one["sid"] == sid and one["open"]), None)
    if found is None:
        raise HTTPException(404, "cette session n'est pas ouverte")
    machine, session = found
    if not session.get("terminal"):
        raise HTTPException(404, "le terminal de cette session est inconnu : son écran ne se copie pas")
    now = int(time.time())
    start = depuis if 0 < now - depuis <= WATCH_MAX_S else now
    # Passé WATCH_MAX_S, la page s'arrête et le dit ; un geste la relance.
    is_over = depuis > 0 and now - depuis > WATCH_MAX_S
    screen = None if is_over else request.app.state.screens.watch(sid, machine["machine"])
    return respond(ui_screen.page(person, session, machine["machine"], screen, start, is_over))
