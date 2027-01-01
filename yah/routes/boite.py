"""Une demande dans le navigateur de la personne, et ses tasks. Comme /edit : l'entrée
reconnaît la personne (entry.py), un POST n'est admis que de l'origine de yah, rien n'entre dans la page
sans être échappé. Un geste fait ici est signé du canal « page » : c'est la seule preuve que la personne a
répondu, et non une session.
"""
import datetime
import re
import urllib.parse
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import actors, agenda, awaiting, gestures, progress, settings, site, tasks, threads, ui_boite, ui_demands, ui_equipe, ui_steps, ui_tasks
from ..rules import PERSON, TRANSVERSE, Refused
from ..team import team
from .edit import HEADERS, Person, person_of, respond, same_origin

router = APIRouter()
Fields = dict[str, str]
# Les pages où une demande montre son étoile.
STARRED_FROM = re.compile(r"/(equipe|taches|(projet|role|demande)/[^/\\]+)")


async def form(request: Request) -> Fields:
    fields = urllib.parse.parse_qs((await request.body()).decode(), keep_blank_values=True)
    return {name: values[0] for name, values in fields.items()}


def back(target: str) -> RedirectResponse:
    return RedirectResponse(target, status_code=303, headers=HEADERS)


def detail(error: Exception) -> tuple[str, int]:
    if isinstance(error, HTTPException):
        text = error.detail["message"] if isinstance(error.detail, dict) else error.detail
        return text, error.status_code
    return str(error), 422


@router.get("/")
def home() -> RedirectResponse:
    """L'adresse nue de yah mène à « Pour moi ». Qui n'est pas reconnu l'apprend là."""
    return back("/a-faire")


@router.get("/boite")
def index(_: Person = Depends(person_of)) -> RedirectResponse:
    """L'ancienne liste de la boîte, encore dans des signets : « Pour moi » la remplace."""
    return back("/a-faire")


def crew_of(conn, one: dict, is_passable: bool) -> dict[str, dict]:
    """Les rôles et leurs sessions, par nom, pour une demande ouverte que la personne peut confier à un autre ; vide sinon."""
    return progress.by_name(team(conn)) if one["status"] == "ouverte" and is_passable else {}


def thread_view(request: Request, person: Person, number: int, message: str = "", status: int = 200,
                draft: str = "") -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        row = threads.one(conn, number)
        one = {**threads.whole(conn, [row])[0], "column": agenda.column(row)}
        # Un humain d'un groupe la porte, seul ou à deux : il lit ce qu'elle y écrit (humans.py).
        one["guest"] = next((row[f"{side}_name"] for side in ("assignee", "partner") if row[f"{side}_key"] and gestures.is_human(conn, row[f"{side}_key"])), None)
        one["canHandOver"] = "handOver" in tasks.can(one, tasks.humans(conn))
        # Ce qu'elle n'a pas dans sa boîte se lit depuis le projet du rôle qui le porte, sinon qui l'a écrit.
        is_hers = any(reader["actor"] == PERSON for reader in one["readers"])
        role = None if is_hers else actors.named(conn, one["assignee"] or one["author"] or "")
        # Ce qu'un humain d'un groupe lui demande pour une session, c'est elle qui le lui passe (humans.py).
        is_passable = one["assignee"] != PERSON or row["author_key"] is not None and gestures.is_human(conn, row["author_key"])
        crew = crew_of(conn, one, is_passable)
        carrier = crew.get(one["assignee"])
        if carrier:
            carrier, = site.with_doors(conn, [carrier])
    known = [name for name, each in crew.items() if each["rank"] is not None]
    # Ce qui la règle : la session de son agent, l'étoile, quand la faire, la découper, la confier à un autre.
    side = "".join((ui_equipe.carrier_session(carrier) if carrier else "", ui_demands.star_button(one, is_named=True), ui_tasks.when_form(one),
                    ui_steps.add_form(one, known) if known else "", ui_steps.pass_form(one, known) if is_passable else ""))
    is_doing = carrier is not None and carrier["now"] is not None and carrier["now"]["id"] == one["id"] and not carrier["waitsOn"]
    trail = "" if is_hers else ui_demands.home(one, role and (role["group_name"] or TRANSVERSE))
    return respond(ui_boite.thread_page(person, one, message, draft, trail, ui_demands.facts(one), ui_steps.section(one, crew),
                                        side, ui_tasks.FORM_STYLE + ui_steps.STYLE, carrier["stalledSince"] if is_doing else None), status)


@router.get("/demande/{number}", response_class=HTMLResponse)
@router.get("/boite/{number}", response_class=HTMLResponse)
def show(number: int, request: Request, ok: str = "", person: Person = Depends(person_of)) -> Response:
    """La personne lit tout échange, même entre deux rôles, et écrit dans toute demande ouverte."""
    if settings.has_screens():
        return back(f"/taches/{number}")
    return thread_view(request, person, number, ui_boite.done(ok[:20]))


def perform(request: Request, person: Person, work: Callable[..., None]) -> None:
    """Un geste de la personne, dans sa transaction."""
    who = gestures.Speaker(PERSON, "page", None, person.sub)
    with request.app.state.pool.connection() as conn, conn.transaction():
        gestures.begin(conn)
        work(conn, who)
    request.app.state.marks.advance("threads")


def up_to(fields: Fields) -> int:
    """Le dernier message que la page montrait : ce qui est arrivé depuis reste non lu."""
    if not fields.get("upTo", "").isdigit():
        raise HTTPException(400, "formulaire incomplet : « upTo » attendu")
    return int(fields["upTo"])


def text_of(fields: Fields) -> str | None:
    return fields.get("text", "").replace("\r\n", "\n").strip() or None


def answer(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    choice = fields.get("choice", "")
    tasks.answer(conn, who, number, text_of(fields), int(choice) if choice.isdigit() else None, up_to(fields))


def finish(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    tasks.finish(conn, who, number, text_of(fields), up_to(fields))


def hand_over(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    tasks.hand_over(conn, who, number, text_of(fields), up_to(fields))


def put_off(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    try:
        until = datetime.date.fromisoformat(fields["until"]) if fields.get("until") else None
    except ValueError:
        raise Refused("ce jour n'existe pas")
    gestures.put_off(conn, who, number, until, up_to(fields))


def message(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    if (text := text_of(fields)) is None:
        raise Refused("message vide")
    gestures.write(conn, who, number, text, None)


def close(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    tasks.close(conn, who, number, up_to(fields))


def reopen(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    if (text := text_of(fields)) is None:
        raise Refused("texte vide")
    tasks.reopen(conn, who, number, text, up_to(fields))


def mark_read(_conn, _who: gestures.Speaker, _number: int, _fields: Fields) -> None:
    """Rien de plus que ce que fait chaque geste : marquer lu ce que la page montrait."""


GESTURES = {"reponse": answer, "message": message, "close": close, "fini": finish, "rendre": hand_over, "ranger": put_off, "rouvrir": reopen, "lu": mark_read}


@router.post("/demande/{number}/etoile", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def star_page(number: int, request: Request, person: Person = Depends(person_of)):
    """La personne tient à cette demande, ou n'y tient plus ; la page d'où elle le dit se remontre."""
    fields = await form(request)
    if fields.get("on") not in ("0", "1"):
        raise HTTPException(400, "on : 0 ou 1")

    try:
        await run_in_threadpool(perform, request, person, lambda conn, who: tasks.star(conn, who, number, fields["on"] == "1"))
    except HTTPException as error:
        text, status = detail(error)
        return await run_in_threadpool(thread_view, request, person, number, ui_boite.note("bad", f"Refusé : {text}."), status)
    # same_origin l'a vérifié : la page d'avant est de yah.
    # Son seul chemin est repris, avec la case de la matrice qu'elle montrait.
    came = urllib.parse.urlsplit(request.headers.get("referer", ""))
    case = urllib.parse.parse_qs(came.query).get("case", [""])[0]
    if not STARRED_FROM.fullmatch(came.path):
        return back(f"/demande/{number}")
    return back(ui_tasks.link(came.path, case) if case in ui_tasks.LISTS else came.path)


@router.post("/demande/{number}/relancer", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def resume_page(number: int, request: Request, person: Person = Depends(person_of)):
    """Elle relance l'agent qui s'est arrêté sur cette tâche."""
    try:
        await run_in_threadpool(perform, request, person, lambda conn, who: awaiting.resume(conn, who, number))
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(thread_view, request, person, number, ui_boite.note("bad", f"Refusé : {text}."), status)
    return back(f"/demande/{number}?ok=relancee")


def add_step(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    tasks.add_step(conn, who, number, fields.get("subject", ""), fields.get("role", ""), text_of(fields))


@router.post("/demande/{number}/etape", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def step_page(number: int, request: Request, person: Person = Depends(person_of)):
    fields = await form(request)
    try:
        await run_in_threadpool(perform, request, person, lambda conn, who: add_step(conn, who, number, fields))
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(thread_view, request, person, number, ui_boite.note("bad", f"Rien n'est ajouté : {text}."), status)
    return back(f"/demande/{number}?ok=etape")


def pass_on(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    if not fields.get("version", "").isdigit():
        raise HTTPException(400, "formulaire incomplet")
    tasks.assign(conn, who, number, fields.get("role", ""), text_of(fields), int(fields["version"]))


@router.post("/demande/{number}/passer", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def pass_page(number: int, request: Request, person: Person = Depends(person_of)):
    fields = await form(request)
    try:
        await run_in_threadpool(perform, request, person, lambda conn, who: pass_on(conn, who, number, fields))
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(thread_view, request, person, number, ui_boite.note("bad", f"Rien n'est changé : {text}."), status)
    return back(f"/demande/{number}?ok=passer")


@router.post("/boite/{number}/{gesture}", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def gesture_page(number: int, gesture: str, request: Request, person: Person = Depends(person_of)):
    if gesture not in GESTURES:
        raise HTTPException(404, "geste inconnu")
    fields = await form(request)

    target = f"/a-faire?ok={gesture}&n={number}"

    def work(conn, who):
        nonlocal target
        GESTURES[gesture](conn, who, number, fields)
        gestures.read(conn, who, number, up_to(fields))
        # Un mot sur la tâche d'un rôle : elle reste devant cette tâche.
        if gesture == "message" and threads.one(conn, number)["assignee_key"] not in (None, PERSON):
            target = f"/demande/{number}?ok=message"
    try:
        await run_in_threadpool(perform, request, person, work)
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(thread_view, request, person, number, ui_boite.note("bad", f"Refusé : {text}."),
                                       status, fields.get("text", ""))
    return back(target)
