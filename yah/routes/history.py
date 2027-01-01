"""L'historique : pour une session, ce à quoi son rôle, ou un rôle sous lui, a pris part (`GET /history`) ; pour
la personne, tout, dans son navigateur (`/historique`), identifiée comme sur /edit. Lecture seule."""
import re
import urllib.parse
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import HTMLResponse

from .. import actors, history, settings, threads, ui_history
from ..auth import author_of, machine_of
from ..history import CURSOR
from ..names import key_of
from ..rules import TRANSVERSE, ms
from .boite import back
from .edit import Person, person_of, respond
from .threads import reader_key

router = APIRouter()
MAX_QUERY, MAX_RESULT, SHOWN = 200, 400, 50
Status = Literal["faite", "abandonnee"]


@router.get("/history")
def find(request: Request, machine: str = Depends(machine_of), q: Annotated[str, Query(max_length=MAX_QUERY)] = "",
         family: Literal["roles", "person", "self"] | None = None, group: str | None = None, actor: str | None = None,
         status: Status | None = None, since: int | None = None, until: int | None = None,
         before: Annotated[str | None, Query(pattern=CURSOR)] = None, limit: Annotated[int, Query(ge=1, le=100)] = 20,
         yah_role: str | None = Header(default=None), yah_session: str | None = Header(default=None)) -> dict:
    author = author_of(request, machine, yah_role, yah_session, None)
    with request.app.state.pool.connection() as conn:
        me = reader_key(conn, author)
        if actor is not None:
            actors.check_name(actor)
        reader = frozenset() if me is None else actors.chart(conn).with_those_under(me)
        wanted = history.Wanted(reader, q, family, group, None if actor is None else key_of(conn, actor), status, since, until)
        rows, following = history.page(conn, wanted, limit, before)
        said = history.said(conn, rows)
    return {"threads": [{**threads.header(row), "result": cut(said.get(row["id"]))} for row in rows], "next": following}


def cut(text: str | None) -> str | None:
    return text if text is None or len(text) <= MAX_RESULT else text[:MAX_RESULT].rsplit(" ", 1)[0] + "…"


def today() -> int:
    """Le début du jour, en millisecondes."""
    return ms(datetime.now(settings.timezone()).replace(hour=0, minute=0, second=0, microsecond=0))


@router.get("/historique", response_class=HTMLResponse)
def show(request: Request, q: str = "", voir: str = "", projet: str = "", role: str = "", etat: str = "", avant: str = "",
         person: Person = Depends(person_of)) -> Response:
    """Une valeur inconnue dans l'adresse compte pour absente."""
    if settings.has_screens_end():
        family = ui_history.FAMILIES.get(voir, (None,))[0]
        given = {"voir": "finies", "q": q[:MAX_QUERY], "groupe": projet, "role": role, "famille": family, "etat": etat if etat in ui_history.STATES else ""}
        return back("/taches?" + urllib.parse.urlencode({name: value for name, value in given.items() if value}))
    asked = ui_history.Asked(
        q=q.strip()[:MAX_QUERY], family=voir if voir in ui_history.FAMILIES else "tout", group=projet, role=role,
        status=etat if etat in ui_history.STATES else "", before=avant if re.fullmatch(CURSOR, avant) else "")
    with request.app.state.pool.connection() as conn:
        wanted = history.Wanted(q=asked.q, family=None if asked.family == "tout" else ui_history.FAMILIES[asked.family][0],
                                group=asked.group or None, actor=key_of(conn, role) if role else None, status=asked.status or None)
        rows, following = history.page(conn, wanted, SHOWN, asked.before or None)
        said = history.said(conn, rows)
        homes = history.homes(conn, rows)
        whole = [{**one, "result": said.get(one["id"]), "home": homes[one["id"]]} for one in threads.whole(conn, rows)]
        tally = history.tally(conn, history.Wanted(actor=wanted.actor, since=today()))
        found = history.count(conn, wanted) if asked.q else None
        groups = [row["name"] for row in conn.execute("SELECT name FROM projects ORDER BY status, name").fetchall()]
    return respond(ui_history.index(person, asked, whole, following, tally, found, [*groups, TRANSVERSE]))
