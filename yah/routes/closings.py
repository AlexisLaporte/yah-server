"""Ce qu'une machine a à fermer (closings.py) : elle le lit, le prend, et dit par un code pourquoi elle n'a pas fermé. Le chef du rôle le demande par
l'outil role."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from .. import closings
from .openings import itself

router = APIRouter(prefix="/machines/{machine}/closings")


class Refused(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: closings.Refusal


@router.get("")
def waiting(request: Request, me: str = Depends(itself)) -> dict:
    with request.app.state.pool.connection() as conn:
        return {"closings": closings.waiting(conn, me)}


@router.post("/{number}/take")
def take(number: int, request: Request, me: str = Depends(itself)) -> dict:
    with request.app.state.pool.connection() as conn, conn.transaction():
        return closings.take(conn, me, number)


@router.post("/{number}/refuse", status_code=204)
def refuse(number: int, given: Refused, request: Request, me: str = Depends(itself)) -> None:
    with request.app.state.pool.connection() as conn, conn.transaction():
        closings.refuse(conn, me, number, given.code)
