"""Plusieurs textes d'un coup, chacun sur sa version : tous passent ou aucun (scripts/fiches.py)."""
from contextlib import contextmanager
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import texts
from ..auth import Author, author_of
from ..documents import Text, public
from ..locks import lock
from ..rules import Refused

router = APIRouter()
MAX_BATCH = 200
MAX_BATCH_BYTES = 8 * 1024 * 1024


class BatchWrite(BaseModel):
    """Une écriture du lot : `version` est celle sur laquelle elle s'appuie (0 : texte neuf)."""
    model_config = ConfigDict(extra="forbid")
    group: str
    kind: Literal["brief", "current", "role"]
    name: str = ""
    body: str
    version: int = Field(ge=0)


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    writes: list[BatchWrite] = Field(min_length=1, max_length=MAX_BATCH)


def text_of(one: BatchWrite) -> Text:
    if (one.kind == "role") != bool(one.name):
        raise HTTPException(422, f"{one.kind} : « name » attendu pour une fiche de rôle, et pour elle seule")
    return Text(one.group, "chantier" if one.kind == "current" else one.kind, one.name)


@router.post("/batch")
def batch(payload: Batch, request: Request, author: Author = Depends(author_of)) -> dict:
    """Refusé, le lot répond le code de la première écriture refusée, avec son rang et son texte."""
    if sum(len(one.body.encode()) for one in payload.writes) > MAX_BATCH_BYTES:
        raise HTTPException(422, f"lot : {MAX_BATCH_BYTES // (1024 * 1024)} Mio de textes au plus")
    wanted, seen = [], set()
    for rank, one in enumerate(payload.writes, 1):
        with refused_as(rank, one):
            text = text_of(one)
            if (text.group, text.kind, text.name_key) in seen:
                raise HTTPException(422, "le même texte deux fois dans le lot")
            seen.add((text.group, text.kind, text.name_key))
            texts.check_form(text, one.body, author)
        wanted.append(text)
    rows = []
    with request.app.state.pool.connection() as conn, conn.transaction():
        wanted = [texts.resolve(conn, text) for text in wanted]
        # Tous les verrous d'abord : deux lots croisés ne s'attendent pas l'un l'autre.
        lock(conn, *(text.lock for text in wanted))
        for rank, (one, text) in enumerate(zip(payload.writes, wanted), 1):
            with refused_as(rank, one):
                rows.append(texts.write(conn, text, one.body, author, one.version))
    request.app.state.marks.advance("documents", "actors", "projects")
    return {"written": [public(row, with_body=False) for row in rows]}


@contextmanager
def refused_as(rank: int, one: BatchWrite):
    """Une écriture refusée refuse le lot, en disant laquelle."""
    where = f"écriture {rank} ({one.group}/{one.kind}{'/' + one.name if one.name else ''})"
    try:
        yield
    except HTTPException as error:
        raise HTTPException(error.status_code, f"{where} : {error.detail}") from error
    except Refused as error:
        raise HTTPException(422, f"{where} : {error}") from error
