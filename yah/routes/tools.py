"""Les outils des sessions (yah/tools), pour l'extension Claude Code : leurs consignes, et chaque appel."""
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from .. import idempotency, tools
from ..auth import Author, author_of, machine_of
from ..tools.call import Call, Question, Refusal

router = APIRouter()


class Asked(BaseModel):
    """Un appel : les paramètres tels que la session les donne. `confirmed` : la personne a répondu oui à la question
    que yah lui a posée au premier envoi."""
    model_config = ConfigDict(extra="forbid")
    arguments: dict
    confirmed: bool = False


@router.get("/tools")
def read(_: str = Depends(machine_of)) -> dict:
    """Les outils à déclarer ; `here` : les paramètres auxquels l'extension répond elle-même, sur sa machine."""
    return {"version": tools.version(), "tools": [
        {**one, "here": list(getattr(tools.TOOLS[one["name"]], "HERE", ()))} for one in tools.definitions()]}


@router.post("/tools/{name}")
def call(name: str, payload: Asked, request: Request, author: Author = Depends(author_of),
         idempotency_key: str | None = Header(default=None)) -> dict:
    """La réponse de l'outil, et les fils touchés. Refusé : 422, la raison écrite pour la session. À confirmer par
    la personne : 409, avec la question ; le même appel revient avec `confirmed`."""
    if name not in tools.TOOLS:
        raise HTTPException(404, f"outil inconnu : « {name} »")
    try:
        return perform(request, author, name, payload.arguments, payload.confirmed, idempotency_key)
    except Refusal as refusal:
        raise HTTPException(422, str(refusal))
    except Question as question:
        raise HTTPException(409, {"code": "confirm", "title": question.title, "message": question.text, "options": question.options})


def perform(request: Request, author: Author, name: str, arguments: dict, is_confirmed: bool = False,
            idempotency_key: str | None = None, is_agent: bool = False) -> dict:
    """L'appel, dans une transaction que Refusal et Question annulent."""
    digest = idempotency.digest("tool", name, arguments, is_confirmed, author.role, author.session)
    with request.app.state.pool.connection() as conn, conn.transaction():
        if (done := idempotency.replayed(conn, author.machine, idempotency_key, digest)) is not None:
            return done
        work = Call(conn, author, int(time.time() * 1000), is_confirmed, is_agent, request.app.state.propose, request.app.state.share)
        said = {"text": tools.run(work, name, arguments), "threads": list(work.touched.values()), "then": work.then,
                "version": tools.version()}
        if work.families:
            idempotency.keep(conn, author.machine, idempotency_key, digest, said)
    settle(request, work)
    return said


def settle(request: Request, work: Call) -> None:
    """Après l'écriture : les relèves la voient, et ce qui arrive à la personne part sur ses appareils."""
    request.app.state.marks.advance(*work.families)
    for one in work.arrived:
        request.app.state.push.notify(request.app.state.pool, one)
