"""Les tâches dans le navigateur de la personne : la matrice de toutes les demandes ouvertes que portent les
rôles, et les dates d'une demande (agenda.py). Mêmes règles que la boîte : un geste fait ici est signé du canal « page »."""
import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse

from .. import gestures, settings, threads, ui_boite, ui_demands, ui_tasks
from ..rules import PERSON, Refused
from ..team import team
from .boite import Fields, back, detail, form, perform, thread_view
from .edit import Person, person_of, respond, same_origin
from .shell import shell

router = APIRouter()


@router.get("/taches", response_class=HTMLResponse)
def index(request: Request, case: str = "", person: Person = Depends(person_of)) -> HTMLResponse:
    if settings.has_screens():
        return respond(shell())
    with request.app.state.pool.connection() as conn:
        rows = threads.select(conn, "t.status = 'ouverte' AND t.assignee_key <> %s", (PERSON,), "t.id")
        rests = ui_demands.rests([one for group in team(conn)["groups"] for one in group["roles"]])
    return respond(ui_tasks.page(person, threads.placed(rows), case, rests))


def day_in(fields: Fields, name: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(fields[name]) if fields.get(name) else None
    except ValueError:
        raise Refused("une date est illisible") from None


def arrange(conn, who: gestures.Speaker, number: int, fields: Fields) -> None:
    (one,) = threads.placed([threads.one(conn, number)])
    if fields.get("when") not in ui_tasks.COLUMNS or not fields.get("version", "").isdigit() or fields.get("priority", "") not in ("", *ui_tasks.PRIORITIES):
        raise HTTPException(400, "formulaire incomplet")
    changes = ui_tasks.wished(one, fields["when"], day_in(fields, "due"), day_in(fields, "reminder"), fields.get("drop", ""))
    if (priority := fields.get("priority") or None) != one["priority"]:
        changes["priority"] = priority
    if changes:
        gestures.change(conn, who, number, gestures.Change(given=frozenset(changes), **changes), int(fields["version"]))


@router.post("/demande/{number}/quand", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
async def when_page(number: int, request: Request, person: Person = Depends(person_of)):
    """Quand la faire : sa file, ses rappels, son échéance, sa priorité, en un seul geste."""
    fields = await form(request)
    try:
        await run_in_threadpool(perform, request, person, lambda conn, who: arrange(conn, who, number, fields))
    except (HTTPException, Refused) as error:
        text, status = detail(error)
        return await run_in_threadpool(thread_view, request, person, number, ui_boite.note("bad", f"Rien n'est changé : {text}."), status)
    return back(f"/demande/{number}?ok=quand")
