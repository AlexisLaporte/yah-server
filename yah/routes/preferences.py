"""Les réglages de la personne (preferences.py) : sa page, et ce qu'en lisent les machines et le site."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from .. import preferences, ui, ui_preferences
from ..auth import machine_of
from ..moves import begin
from ..preferences import Rules
from .boite import back, detail, form
from .edit import Person, person_of, respond, same_origin
from .manage import signed
from .site import reader

router = APIRouter()


@router.get("/preferences")
def read(_: str = Depends(machine_of)) -> preferences.Known:
    """Les règles en vigueur, pour l'extension et le centre des sessions."""
    return preferences.known()


@router.get("/api/preferences")
def shown(_: Person = Depends(reader)) -> Rules:
    return preferences.current()


def page(request: Request, person: Person, note: str = "", status: int = 200) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        found, history = preferences.latest(conn), preferences.history(conn)
    return respond(ui_preferences.page(person, found.rules, found.version, history, note), status)


@router.get("/reglages", response_class=HTMLResponse)
def index(request: Request, ok: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    return page(request, person, ui.note("good", "Enregistré : toutes les machines suivent.") if ok else "")


def wished(fields: dict[str, str]) -> Rules:
    """Une case non cochée n'est pas envoyée."""
    given = {name: name in fields if field.annotation is bool else fields.get(name, "") for name, field in Rules.model_fields.items()}
    try:
        return Rules(**given)
    except ValidationError as error:
        names = ", ".join(f"« {ui_preferences.LABELS[str(one['loc'][0])]} »" for one in error.errors())
        raise HTTPException(422, f"valeur hors des limites pour {names}") from None


def save(request: Request, person: Person, fields: dict[str, str]) -> None:
    if not fields.get("version", "").isdigit():
        raise HTTPException(400, "formulaire incomplet")
    rules = wished(fields)
    with request.app.state.pool.connection() as conn:
        with conn.transaction():
            begin(conn)
            preferences.write(conn, rules, signed(person), int(fields["version"]))
        preferences.load(conn)
    request.app.state.marks.advance("threads")


@router.post("/reglages", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def change(request: Request, person: Person = Depends(person_of)):
    fields = await form(request)
    try:
        await run_in_threadpool(save, request, person, fields)
    except HTTPException as error:
        text, status = detail(error)
        return await run_in_threadpool(page, request, person, ui.note("bad", f"Rien n'est changé : {text}."), status)
    return back("/reglages?ok=1")
