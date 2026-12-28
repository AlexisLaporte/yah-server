"""La boîte de la personne, dans son navigateur.

Les demandes qu'elle porte, les fils qu'elle n'a pas lus, et la pause. Comme /edit : l'entrée
reconnaît la personne (entry.py), un POST n'est admis que de l'origine de yah, rien n'entre dans la page
sans être échappé. Un geste fait ici est signé du canal « page » : c'est la seule preuve que la personne a
répondu, et non une session.
"""
import re
import urllib.parse
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import actors, agenda, delivery, gestures, progress, threads, ui_boite, ui_demands, ui_equipe, ui_steps, ui_tasks
from ..rules import PERSON, TRANSVERSE, Refused, is_line, key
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
def home(request: Request) -> RedirectResponse:
    """L'adresse nue de yah mène à l'équipe, la page d'accueil ; un membre, à la sienne. Qui n'est pas reconnu l'apprend là."""
    try:
        is_member = request.app.state.entry.anyone(request).key != PERSON
    except HTTPException:
        is_member = False
    return back("/a-faire" if is_member else "/equipe")


@router.get("/boite", response_class=HTMLResponse)
def index(request: Request, ok: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        waiting, paused = threads.for_person(conn), delivery.public(delivery.load(conn))["paused"]
    return respond(ui_boite.index(person, waiting, paused, ui_boite.done(ok[:20]), push_key=request.app.state.push.public_key))


def crew_of(conn, one: dict) -> dict[str, dict]:
    """Les rôles et leurs sessions, par nom, pour une demande ouverte que porte un rôle ; vide sinon."""
    return progress.by_name(team(conn)) if one["status"] == "ouverte" and one["assignee"] != PERSON else {}


def thread_view(request: Request, person: Person, number: int, message: str = "", status: int = 200,
                draft: str = "") -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        row = threads.one(conn, number)
        one = {**threads.whole(conn, [row])[0], "column": agenda.column(row)}
        # Ce qu'elle n'a pas dans sa boîte se lit depuis le projet du rôle qui le porte, sinon qui l'a écrit.
        is_hers = any(reader["actor"] == PERSON for reader in one["readers"])
        role = None if is_hers else actors.named(conn, one["assignee"] or one["author"] or "")
        crew = crew_of(conn, one)
    carrier = crew.get(one["assignee"])
    known = [name for name, each in crew.items() if each["rank"] is not None]
    steps, when = ui_steps.section(one, crew, known), ui_tasks.when_form(one)
    when += ui_steps.pass_form(one, known)
    # Découpée, ou étape d'une autre : c'est ce qu'on vient y lire. Sinon, de quoi la découper passe après ses dates.
    arranged = steps + when if one["steps"] or one["partOf"] else when + steps
    trail = "" if is_hers else ui_demands.home(one, role and (role["group_name"] or TRANSVERSE))
    return respond(ui_boite.thread_page(person, one, message, draft, trail, ui_demands.facts(one),
                                        ui_demands.star_button(one, is_named=True),
                                        arranged, ui_tasks.FORM_STYLE + ui_steps.STYLE,
                                        ui_equipe.carrier_session(carrier) if carrier else ""), status)


@router.get("/demande/{number}", response_class=HTMLResponse)
@router.get("/boite/{number}", response_class=HTMLResponse)
def show(number: int, request: Request, ok: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    """La personne lit tout échange, même entre deux rôles, et écrit dans toute demande ouverte."""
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
    """La réponse, une option ou un texte libre, clôt la demande."""
    text, choice = text_of(fields), fields.get("choice", "")
    if choice.isdigit():
        gestures.write(conn, who, number, text, int(choice), up_to(fields))
    elif text is not None:
        gestures.close(conn, who, number, "faite", text, threads.one(conn, number)["version"], up_to(fields))
    else:
        raise Refused("réponse vide : choisir une option ou écrire un texte")


def message(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    if (text := text_of(fields)) is None:
        raise Refused("message vide")
    gestures.write(conn, who, number, text, None)


def close(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    gestures.close(conn, who, number, "abandonnee", "Fermée sans réponse.", threads.one(conn, number)["version"],
                   up_to(fields))


def reopen(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    """Une demande close repart chez son porteur ; si c'est la personne, son texte est sa nouvelle réponse."""
    if (text := text_of(fields)) is None:
        raise Refused("texte vide")
    row = gestures.reopen(conn, who, number, text)
    if row["assignee_key"] == PERSON:
        gestures.close(conn, who, number, "faite", text, row["version"], up_to(fields))


def mark_read(_conn, _who: gestures.Speaker, _number: int, _fields: Fields) -> None:
    """Rien de plus que ce que fait chaque geste : marquer lu ce que la page montrait."""


GESTURES = {"reponse": answer, "message": message, "close": close, "rouvrir": reopen, "lu": mark_read}


@router.post("/boite/pause", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def pause_page(request: Request, person: Person = Depends(person_of)):
    fields = await form(request)
    if fields.get("action") not in ("on", "off"):
        raise HTTPException(400, "action : on ou off")
    await run_in_threadpool(pause, request, person, fields["action"] == "on")
    return back(f"/boite?ok={'pause' if fields['action'] == 'on' else 'reprise'}")


def pause(request: Request, person: Person, on: bool) -> None:
    with request.app.state.pool.connection() as conn, conn.transaction():
        delivery.set_pause(conn, on, f"{person.name} (page)")


@router.post("/boite/lu", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def read_all_page(request: Request, person: Person = Depends(person_of)):
    """Toutes les nouvelles que la page montrait ; les demandes restent."""
    seen = up_to(await form(request))

    def work(conn, who):
        for one in threads.for_person(conn):
            shown = [said["id"] for said in threads.messages(conn, [one["id"]])[one["id"]] if said["id"] <= seen]
            if shown and not threads.is_asked(one):
                gestures.read(conn, who, one["id"], shown[-1])
    await run_in_threadpool(perform, request, person, work)
    return back("/boite?ok=lu")


@router.post("/demande/{number}/etoile", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def star_page(number: int, request: Request, person: Person = Depends(person_of)):
    """La personne tient à cette demande, ou n'y tient plus ; la page d'où elle le dit se remontre."""
    fields = await form(request)
    if fields.get("on") not in ("0", "1"):
        raise HTTPException(400, "on : 0 ou 1")

    def work(conn, who):
        row = threads.one(conn, number)
        gestures.check_open(row)
        gestures.star(conn, who, row, fields["on"] == "1")
    try:
        await run_in_threadpool(perform, request, person, work)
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


def add_step(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    """Une étape qu'ajoute la personne, chez le rôle qu'elle choisit."""
    if not (subject := " ".join(fields.get("subject", "").split())) or not is_line(subject, 120):
        raise Refused("dire ce qu'il faut faire, en 120 caractères au plus")
    if key(fields.get("role", "")) in ("", PERSON):
        raise Refused("choisir le rôle qui s'en charge")
    gestures.open_thread(conn, who, gestures.Opening("demande", subject, text_of(fields) or subject, actor=fields["role"], part_of=number))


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
    """La demande change de porteur, puis le mot s'y écrit : lui seul, et l'auteur, le reçoivent."""
    if key(fields.get("role", "")) in ("", PERSON):
        raise Refused("choisir le rôle qui la porte désormais")
    if not fields.get("version", "").isdigit():
        raise HTTPException(400, "formulaire incomplet")
    one = gestures.change(conn, who, number, gestures.Change(given=frozenset({"assignee"}), assignee=fields["role"]), int(fields["version"]))
    if text := text_of(fields):
        gestures.write(conn, who, one["id"], text, None)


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

    target = f"/boite?ok={gesture}"

    def work(conn, who):
        nonlocal target
        GESTURES[gesture](conn, who, number, fields)
        gestures.read(conn, who, number, up_to(fields))
        # Un mot sur la tâche d'un rôle : elle reste devant cette tâche, pas dans sa boîte.
        if gesture == "message" and threads.one(conn, number)["assignee_key"] not in (None, PERSON):
            target = f"/demande/{number}?ok=message"
    try:
        await run_in_threadpool(perform, request, person, work)
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(thread_view, request, person, number, ui_boite.note("bad", f"Refusé : {text}."),
                                       status, fields.get("text", ""))
    return back(target)
