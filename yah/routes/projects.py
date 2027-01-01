"""Les groupes (docs/modele.md) : leur statut, leur dossier de travail, leur brief et leur en cours."""
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from .. import projects, texts
from ..auth import Author, author_of, editor_of, machine_of
from ..documents import Text, public
from ..groups import KINDS
from .versions import Body, expected_version

router = APIRouter()


class Put(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "archived"]
    folder: str | None


class Paint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    color: str | None


@router.get("/projects")
def changed(request: Request, since: int = 0, _: str = Depends(machine_of)):
    """Les groupes changés depuis `since`, textes compris, et le repère d'où repartir ; 304 sinon."""
    mark = request.app.state.marks.get("projects")
    if since >= mark:
        return Response(status_code=304)
    with request.app.state.pool.connection() as conn:
        found = projects.changed(conn, since)
    return {"seq": max([mark, *(one["seq"] for one in found)]), "projects": found}


@router.get("/projects/{group}")
def read(group: str, request: Request, response: Response, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        row = projects.project_of(conn, group)
    response.headers["ETag"] = f'"{row["version"]}"'
    return projects.public(row)


@router.put("/projects/{group}")
def put(group: str, payload: Put, request: Request, response: Response, author: Author = Depends(author_of),
        if_match: str | None = Header(default=None), if_none_match: str | None = Header(default=None)) -> dict:
    expected = expected_version(if_match, if_none_match)
    if author.role is None:
        raise HTTPException(400, "en-tête Yah-Role attendu : on sait toujours quel rôle a changé un groupe")
    with request.app.state.pool.connection() as conn, conn.transaction():
        row = projects.write(conn, group, payload.status, payload.folder, author, expected)
    request.app.state.marks.advance("documents", "projects")
    response.headers["ETag"] = f'"{row["version"]}"'
    return projects.public(row)


@router.get("/projects/{group}/history")
def history(group: str, request: Request, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        return {"versions": projects.history(conn, group)}


@router.put("/projects/{group}/color")
def paint(group: str, payload: Paint, request: Request, author: Author = Depends(editor_of)) -> dict:
    """La couleur du groupe, par un rôle ou par le centre des sessions."""
    with request.app.state.pool.connection() as conn, conn.transaction():
        row = projects.paint(conn, group, payload.color, author)
    request.app.state.marks.advance("projects")
    return projects.public(row)


@router.get("/projects/{group}/{kind}")
def read_text(group: str, kind: Literal["brief", "current"], request: Request, response: Response,
              _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        projects.project_of(conn, group)
        text = Text(group, KINDS[kind])
        row = text.live(conn)
    if row is None:
        raise HTTPException(404, f"pas de {text.label}")
    response.headers["ETag"] = f'"{row["version"]}"'
    return {**public(row), "kind": kind}


@router.put("/projects/{group}/{kind}")
def put_text(group: str, kind: Literal["brief", "current"], payload: Body, request: Request, response: Response,
             author: Author = Depends(author_of),
             if_match: str | None = Header(default=None), if_none_match: str | None = Header(default=None)) -> dict:
    row = texts.save(request, Text(group, KINDS[kind]), payload.body, author, expected_version(if_match, if_none_match))
    response.headers["ETag"] = f'"{row["version"]}"'
    return {**public(row, with_body=False), "kind": kind}
