"""Les réglages de la personne (preferences.py) : sa page, et ce qu'en lisent les machines et le site."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from .. import delivery, preferences, settings, ui, ui_preferences
from ..auth import machine_of
from ..preferences import Rules
from ..space import here
from .account_api import write_pause, write_rules
from .boite import back, detail, form
from .edit import Person, person_of, respond, same_origin
from .shell import shell
from .site import reader

router = APIRouter()
DONE = {"1": "Enregistré : toutes les machines suivent.", "pause": "Tes agents sont en pause.", "reprise": "Tes agents reprennent."}


@router.get("/preferences")
def read(_: str = Depends(machine_of)) -> dict:
    """Les règles en vigueur, pour l'extension et le centre des sessions ; et l'adresse des pages (`site`), qui n'est pas toujours
    celle où les machines appellent. `turnWakes` : un message ne réveille que celui dont c'est le tour. `organisation` et `organisationId` : celle qui répond."""
    return {**preferences.known().model_dump(), "site": settings.origin(), "turnWakes": settings.has_delegates(), "organisation": here().name, "organisationId": here().id}


@router.get("/api/preferences")
def shown(_: Person = Depends(reader)) -> Rules:
    return preferences.current()


def page(request: Request, person: Person, note: str = "", status: int = 200) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        found, history, paused = preferences.latest(conn), preferences.history(conn), delivery.public(delivery.load(conn))["paused"]
    return respond(ui_preferences.page(person, found.rules, found.version, history, paused, request.app.state.push.public_key, note), status)


@router.get("/reglages", response_class=HTMLResponse)
def index(request: Request, ok: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    if settings.has_screens_suite():
        return respond(shell())
    return page(request, person, ui.note("good", DONE.get(ok, DONE["1"])) if ok else "")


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
    write_rules(request, person, wished(fields), int(fields["version"]))


@router.post("/reglages", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def change(request: Request, person: Person = Depends(person_of)):
    fields = await form(request)
    try:
        await run_in_threadpool(save, request, person, fields)
    except HTTPException as error:
        text, status = detail(error)
        return await run_in_threadpool(page, request, person, ui.note("bad", f"Rien n'est changé : {text}."), status)
    return back("/reglages?ok=1")


@router.post("/reglages/pause", dependencies=[Depends(same_origin)])
async def pause(request: Request, person: Person = Depends(person_of)):
    action = (await form(request)).get("action")
    if action not in ("on", "off"):
        raise HTTPException(400, "action : on ou off")
    await run_in_threadpool(write_pause, request, person, action == "on")
    return back(f"/reglages?ok={'pause' if action == 'on' else 'reprise'}")
