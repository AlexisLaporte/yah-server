"""Les rôles et les personnes (docs/modele.md) : lire l'organigramme, et créer, déplacer, ranger,
archiver ou rouvrir un rôle d'une seule écriture ; sa fiche."""
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from .. import actors, gestures, texts
from ..auth import Author, author_of, editor_of, machine_of
from ..documents import Text, public
from .versions import Body, expected_version

router = APIRouter()
Status = Literal["active", "archived"]


class Put(BaseModel):
    """L'état voulu, en entier : seuls peuvent manquer `after` (la place ne change pas), `name` et `helps` (eux non plus)."""
    model_config = ConfigDict(extra="forbid")
    group: str | None
    manager: str | None
    status: Status
    after: str | None = None
    name: str | None = None
    helps: str | None = None


@router.get("/actors")
def changed(request: Request, since: int = 0, status: Status | None = None, _: str = Depends(machine_of)):
    """Les acteurs changés depuis `since` et le repère d'où repartir ; 304 si rien n'a changé. Avec
    `status`, un rôle qui le quitte n'est pas rendu : le filtre sert une lecture, pas un suivi."""
    mark = request.app.state.marks.get("actors")
    if since >= mark:
        return Response(status_code=304)
    with request.app.state.pool.connection() as conn:
        found = actors.changed(conn, since, status)
    return {"seq": max([mark, *(one["seq"] for one in found)]), "actors": found}


@router.get("/actors/{name}")
def read(name: str, request: Request, response: Response, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        row = actors.role_of(conn, name)
        out = actors.shown(conn, row)
    response.headers["ETag"] = f'"{row["version"]}"'
    return out


@router.put("/actors/{name}")
def put(name: str, payload: Put, request: Request, response: Response, author: Author = Depends(editor_of),
        if_match: str | None = Header(default=None), if_none_match: str | None = Header(default=None)) -> dict:
    expected = expected_version(if_match, if_none_match)
    wish = actors.Wish(payload.group, payload.manager, payload.status, payload.after, "after" in payload.model_fields_set,
                       payload.name, payload.helps if "helps" in payload.model_fields_set else actors.KEEP)
    with request.app.state.pool.connection() as conn, conn.transaction():
        row = actors.write(conn, name, wish, author, expected)
        if row["status"] == "archived":
            gestures.give_back(conn, gestures.signer(conn, author), [row["name_key"]], "rôle archivé")
        out = actors.shown(conn, row)
    request.app.state.marks.advance("documents", "actors", "threads", "sessions")
    response.headers["ETag"] = f'"{row["version"]}"'
    return out


@router.get("/actors/{name}/history")
def history(name: str, request: Request, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        return {"versions": actors.history(conn, name)}


@router.get("/actors/{name}/card")
def read_card(name: str, request: Request, response: Response, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        row = actors.card_of(conn, actors.role_of(conn, name))
    if row is None:
        raise HTTPException(404, f"pas de fiche du rôle « {name} »")
    response.headers["ETag"] = f'"{row["version"]}"'
    return public(row)


@router.put("/actors/{name}/card")
def put_card(name: str, payload: Body, request: Request, response: Response, author: Author = Depends(author_of),
             if_match: str | None = Header(default=None), if_none_match: str | None = Header(default=None)) -> dict:
    expected = expected_version(if_match, if_none_match)
    with request.app.state.pool.connection() as conn:
        role = actors.role_of(conn, name)
    row = texts.save(request, Text(actors.home_of(role), "role", role["name"]), payload.body, author, expected)
    response.headers["ETag"] = f'"{row["version"]}"'
    return public(row, with_body=False)
