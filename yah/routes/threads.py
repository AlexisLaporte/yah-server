"""Les fils (docs/modele.md) : leur relève, leurs corps, les vues d'un acteur et leurs gestes
(yah/threads.py, yah/gestures.py)."""
import datetime
import re
from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from .. import actors, gestures, idempotency, threads
from ..auth import Author, author_of, machine_of
from ..pages import Limit
from ..rules import is_line, key
from .versions import expected_version

router = APIRouter()
MAX_IDS = 50
MAX_FOUND = 500
ABOUT = r"^[a-z0-9][a-z0-9.-]{0,39}$"
REF = r"^https://[^\s]+$"
IDS = re.compile(r"^\d{1,18}(,\d{1,18})*$")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
Queue = Literal["now", "later"]
Priority = Literal["P1", "P2", "P3"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class To(Strict):
    actor: str | None = None
    group: str | None = None
    all: Literal[True] | None = None

    @model_validator(mode="after")
    def _one(self):
        if len(self.model_fields_set) != 1 or not (self.actor or self.group or self.all):
            raise ValueError("to : un seul de {actor}, {group} et {all: true}")
        return self


class Fields(Strict):
    """Les champs d'une demande que POST et PATCH partagent."""
    priority: Priority | None = None
    due: datetime.date | None = None
    reminders: list[datetime.date] | None = Field(default=None, max_length=10)
    ref: str | None = Field(default=None, max_length=500, pattern=REF)
    owner: str | None = None
    queue: Queue | None = None
    after: int | None = None

    @field_validator("due", "reminders", mode="before")
    @classmethod
    def _days(cls, value: object, info: ValidationInfo) -> object:
        days = value if info.field_name == "reminders" and isinstance(value, list) else [value]
        if value is not None and not all(isinstance(one, str) and DAY.fullmatch(one) for one in days):
            raise ValueError(f"{info.field_name} : {'des dates' if info.field_name == 'reminders' else 'une date'} AAAA-MM-JJ")
        return value

    @field_validator("owner")
    @classmethod
    def _owner(cls, value: str | None) -> str | None:
        if value is not None and not is_line(value, 80):
            raise ValueError("owner : 1 à 80 caractères, sans caractère de contrôle")
        return value


class Open(Fields):
    kind: Literal["info", "demande"]
    to: To
    subject: str
    text: str | None = None
    blocking: bool = False
    options: list[str] | None = Field(default=None, min_length=2, max_length=3)
    about: str | None = Field(default=None, pattern=ABOUT)

    @field_validator("subject")
    @classmethod
    def _subject(cls, value: str) -> str:
        if not is_line(value, 120) or not value.strip():
            raise ValueError("subject : une ligne de 1 à 120 caractères, sans caractère de contrôle")
        return value

    @field_validator("options")
    @classmethod
    def _options(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and not all(is_line(one, 80) for one in value):
            raise ValueError("options : 1 à 80 caractères chacune, sans caractère de contrôle")
        return value

    @model_validator(mode="after")
    def _shape(self):
        if self.kind == "info" and self.model_fields_set - {"kind", "to", "subject", "text"}:
            raise ValueError("une info n'a que to, subject et text")
        return self


class Message(Strict):
    text: str | None = None
    choice: int | None = Field(default=None, ge=0, le=2)
    # Le dernier message que la personne avait sous les yeux : obligatoire quand c'est elle qui répond.
    upTo: int | None = None


class Change(Fields):
    blocking: bool | None = None
    assignee: str | None = None
    starred: bool | None = None

    @model_validator(mode="after")
    def _given(self):
        if not self.model_fields_set:
            raise ValueError("rien à changer")
        for name in ("queue", "blocking", "assignee", "starred"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} : une valeur attendue")
        return self


class Close(Strict):
    status: Literal["faite", "abandonnee"]
    result: str
    upTo: int | None = None


class Reopen(Strict):
    text: str


class Read(Strict):
    upTo: int


def reader_key(author: Author) -> str | None:
    return None if author.role is None else key(author.role)


@router.get("/threads")
def find(request: Request, machine: str = Depends(machine_of), since: int = 0, after: int = 0, limit: int = Limit,
         ids: str | None = Query(default=None, max_length=1000), assignee: str | None = None,
         closedSince: int = 0, closedUntil: int | None = None, yah_role: str | None = Header(default=None),
         yah_session: str | None = Header(default=None)):
    """Trois lectures : la relève (`since`), des fils avec leurs corps (`ids`), les demandes closes d'un
    porteur (`assignee`). Les deux dernières dépendent de qui lit : Yah-Session, et Yah-Role s'il en a un."""
    if ids is not None and assignee is not None:
        raise HTTPException(422, "ids ou assignee, pas les deux")
    if ids is None and assignee is None:
        return collect(request, since, after, limit)
    author = author_of(request, machine, yah_role, yah_session, None)
    if ids is not None:
        return bodies(request, ids, author)
    return closed(request, assignee, closedSince, closedUntil, author)


def collect(request: Request, since: int, after: int, limit: int):
    """Les fils changés depuis le repère `since`, sans les corps, dans l'ordre de `seq` ; 304 si rien.
    since=0 : ce qui vit encore (demandes ouvertes, fils que quelqu'un n'a pas lus). `more: true` : la
    suite avec le même `since` et after=<dernier seq> ; `seq` est le repère à garder une fois `more` faux."""
    mark = request.app.state.marks.get("threads")
    if after == 0 and since >= mark:
        return Response(status_code=304)
    with request.app.state.pool.connection() as conn:
        rows = threads.select(conn, "t.seq > %s" + ("" if since else f" AND {threads.LIVE}"), (max(since, after),),
                              limit=limit + 1)
    kept = rows[:limit]
    return {"seq": max([mark, *(row["seq"] for row in kept)]), "more": len(rows) > limit,
            "threads": [threads.header(row) for row in kept]}


def bodies(request: Request, ids: str, author: Author) -> dict:
    """Des fils avec leurs messages, désignés par leur numéro ou celui d'un de leurs messages : ceux que
    l'appelant peut lire, les autres manquent."""
    if not IDS.fullmatch(ids) or len(numbers := {int(one) for one in ids.split(",")}) > MAX_IDS:
        raise HTTPException(422, f"ids : {MAX_IDS} numéros au plus, séparés par des virgules")
    with request.app.state.pool.connection() as conn:
        rows = threads.select(conn, "t.id IN (SELECT thread_id FROM thread_messages WHERE id = ANY(%s))",
                              (list(numbers),), "t.id")
        rows = threads.readable(conn, actors.chart(conn), rows, reader_key(author))
        return {"threads": threads.whole(conn, rows)}


def closed(request: Request, assignee: str, since: int, until: int | None, author: Author) -> dict:
    """Les demandes closes d'un porteur entre deux dates (millisecondes), les plus récentes d'abord, 500
    au plus, avec leur résultat pour qui peut les lire (null sinon)."""
    with request.app.state.pool.connection() as conn:
        row = actors.get(conn, key(assignee))
        if row is None:
            raise HTTPException(404, f"acteur inconnu : « {assignee} »")
        rows = threads.select(
            conn, """t.assignee_key = %s AND t.closed_at >= to_timestamp(%s / 1000.0)
                     AND (%s::bigint IS NULL OR t.closed_at < to_timestamp(%s / 1000.0))""",
            (row["name_key"], since, until, until), "t.closed_at DESC, t.id DESC", MAX_FOUND)
        mine = [one["id"] for one in threads.readable(conn, actors.chart(conn), rows, reader_key(author))]
        said = threads.results(conn, mine)
    return {"threads": [{**threads.header(one), "result": said.get(one["id"])} for one in rows]}


@router.get("/threads/{number}")
def read_one(number: int, request: Request, response: Response, author: Author = Depends(author_of)) -> dict:
    """Le fil et ses messages, par son numéro ou celui d'un de ses messages ; 404 pour qui n'a pas à le lire."""
    with request.app.state.pool.connection() as conn:
        row = threads.one(conn, number)
        if not threads.readable(conn, actors.chart(conn), [row], reader_key(author)):
            raise threads.missing(number)
        (out,) = threads.whole(conn, [row])
    response.headers["ETag"] = f'"{row["version"]}"'
    return out


@router.get("/actors/{name}/views")
def read_views(name: str, request: Request, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        row = actors.get(conn, actors.check_name(name))
        if row is None:
            raise HTTPException(404, f"acteur inconnu : « {name} »")
        return threads.views(conn, row["name_key"])


def perform(request: Request, response: Response, author: Author, channel: str | None,
            work: Callable[..., dict], idempotency_key: str | None = None, *parts: object, notifies: bool = False) -> dict:
    """Un geste dans sa transaction, rejouable avec Idempotency-Key ; rend l'en-tête du fil. `notifies` : il
    peut faire arriver une demande à la personne."""
    digest = idempotency.digest(*parts, author.role, author.session, channel)
    with request.app.state.pool.connection() as conn, conn.transaction():
        gestures.begin(conn)
        done = idempotency.replayed(conn, author.machine, idempotency_key, digest)
        out = done
        if done is None:
            out = threads.header(work(conn, gestures.speaker(conn, author, channel)))
            idempotency.keep(conn, author.machine, idempotency_key, digest, out)
    request.app.state.marks.bump("threads", out["seq"])
    if notifies and done is None:
        request.app.state.push.notify(request.app.state.pool, out)
    response.headers["ETag"] = f'"{out["version"]}"'
    return out


@router.post("/threads", status_code=201)
def open_thread(payload: Open, request: Request, response: Response, author: Author = Depends(author_of),
                yah_channel: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)) -> dict:
    wish = gestures.Opening(
        actor=payload.to.actor, group=payload.to.group, to_all=bool(payload.to.all), is_placed="after" in payload.model_fields_set,
        **payload.model_dump(exclude={"to"}))
    return perform(request, response, author, yah_channel, lambda conn, who: gestures.open_thread(conn, who, wish),
                   idempotency_key, "open", payload.model_dump(mode="json"), notifies=True)


@router.post("/threads/{number}/messages", status_code=201)
def write(number: int, payload: Message, request: Request, response: Response, author: Author = Depends(author_of),
          yah_channel: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)) -> dict:
    """Avec `choice`, le porteur retient une des options : c'est le résultat de la demande, qui est close."""
    return perform(request, response, author, yah_channel,
                   lambda conn, who: gestures.write(conn, who, number, payload.text, payload.choice, payload.upTo),
                   idempotency_key, "write", number, payload.model_dump())


@router.patch("/threads/{number}")
def change(number: int, payload: Change, request: Request, response: Response, author: Author = Depends(author_of),
           yah_channel: str | None = Header(default=None), if_match: str | None = Header(default=None)) -> dict:
    expected = expected_version(if_match, None)
    wish = gestures.Change(given=frozenset(payload.model_fields_set), **payload.model_dump())
    return perform(request, response, author, yah_channel,
                   lambda conn, who: gestures.change(conn, who, number, wish, expected), notifies="assignee" in wish.given)


@router.post("/threads/{number}/close")
def close(number: int, payload: Close, request: Request, response: Response, author: Author = Depends(author_of),
          yah_channel: str | None = Header(default=None), if_match: str | None = Header(default=None),
          idempotency_key: str | None = Header(default=None)) -> dict:
    expected = expected_version(if_match, None)
    return perform(request, response, author, yah_channel,
                   lambda conn, who: gestures.close(conn, who, number, payload.status, payload.result, expected, payload.upTo),
                   idempotency_key, "close", number, payload.model_dump())


@router.post("/threads/{number}/reopen")
def reopen(number: int, payload: Reopen, request: Request, response: Response, author: Author = Depends(author_of),
           yah_channel: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)) -> dict:
    return perform(request, response, author, yah_channel,
                   lambda conn, who: gestures.reopen(conn, who, number, payload.text),
                   idempotency_key, "reopen", number, payload.model_dump(), notifies=True)


@router.post("/threads/{number}/read")
def mark_read(number: int, payload: Read, request: Request, response: Response, author: Author = Depends(author_of),
              yah_channel: str | None = Header(default=None)) -> dict:
    return perform(request, response, author, yah_channel,
                   lambda conn, who: gestures.read(conn, who, number, payload.upTo))
