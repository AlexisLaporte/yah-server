"""Ce qu'une machine a à ouvrir (openings.py) : elle le lit, le prend, et dit par un code pourquoi elle n'a pas ouvert. La personne le demande par le
site (routes/site.py) ; aucune machine ne le peut."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from .. import openings
from ..auth import machine_of

router = APIRouter(prefix="/machines/{machine}/openings")


def itself(machine: str, me: str = Depends(machine_of)) -> str:
    if machine != me:
        raise HTTPException(403, f"ce jeton est celui de la machine « {me} », pas de « {machine} »")
    return me


class Refused(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: openings.Refusal


@router.get("")
def waiting(request: Request, me: str = Depends(itself)) -> dict:
    with request.app.state.pool.connection() as conn:
        return {"openings": openings.waiting(conn, me)}


@router.post("/{number}/take")
def take(number: int, request: Request, me: str = Depends(itself)) -> dict:
    with request.app.state.pool.connection() as conn, conn.transaction():
        found = openings.take(conn, me, number)
    request.app.state.marks.advance("openings")
    return found


@router.post("/{number}/refuse", status_code=204)
def refuse(number: int, given: Refused, request: Request, me: str = Depends(itself)) -> None:
    with request.app.state.pool.connection() as conn, conn.transaction():
        openings.refuse(conn, me, number, given.code)
    request.app.state.marks.advance("openings")
