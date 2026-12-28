"""Une machine s'inscrit et demande ses jetons (yah/keys.py). Rien ici n'approuve ni ne révoque : ce sera à la personne, sur une page qui reste à faire."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import keys
from ..auth import address_of, admitted

router = APIRouter(dependencies=[Depends(admitted)])


class Enrolment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    machine: str
    publicKey: str = Field(max_length=100)


class Asked(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assertion: str = Field(max_length=2000)


@router.post("/machines/enrol", status_code=201)
def enrol(given: Enrolment, request: Request, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    address = address_of(request)
    request.app.state.tries.count(address)
    with request.app.state.pool.connection() as conn, conn.transaction():
        made = keys.enrol(conn, given.machine, keys.parse_key(given.publicKey), address)
    return {"code": made.code, "fingerprint": made.fingerprint, "expiresIn": made.expires_in, "audience": keys.audience()}


@router.post("/machines/token")
def token(given: Asked, request: Request, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    address = address_of(request)
    request.app.state.tries.count(address)
    with request.app.state.pool.connection() as conn, conn.transaction():
        made = keys.issue(conn, given.assertion, address)
    if made is None:
        raise HTTPException(403, "cette machine n'a pas le droit de parler de ce réseau")
    return {"token": made, "expiresIn": keys.TOKEN_S}
