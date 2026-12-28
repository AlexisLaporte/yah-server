"""La conversation d'une session regardée, envoyée par l'extension d'une machine sans programme du direct (routes/screens.py) :
elle demande lesquelles sont regardées, puis les envoie. Rien n'en est gardé (yah/direct.py)."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from ..auth import machine_of
from ..direct import Talk, Turn

router = APIRouter()


class Turns(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turns: list[Turn] = Field(max_length=40)


def own(machine: str, me: str) -> None:
    if machine != me:
        raise HTTPException(403, f"ce jeton est celui de la machine « {me} », pas de « {machine} »")


@router.get("/machines/{machine}/talks")
async def watched(machine: str, request: Request, me: str = Depends(machine_of)) -> dict:
    """Aucune si le programme du direct les envoie déjà."""
    own(machine, me)
    direct = request.app.state.direct
    link = direct.links.get(machine)
    return {"watched": [] if link and link.has_talks else direct.watched(machine, "talk")}


@router.put("/machines/{machine}/talks/{sid}", status_code=204)
async def put(machine: str, sid: str, given: Turns, request: Request, me: str = Depends(machine_of)) -> Response:
    own(machine, me)
    talk = await run_in_threadpool(Talk(sid=sid, turns=given.turns).cleaned)
    if not request.app.state.direct.take(machine, talk):
        raise HTTPException(409, "personne ne regarde cette session : ses échanges ne sont pas pris")
    return Response(status_code=204)
