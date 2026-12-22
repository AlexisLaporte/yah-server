"""L'équipe dans le navigateur de la personne, page d'accueil de yah : ses projets, ce qui
s'y passe et ce qui l'attend (yah/team.py, lexique du README).
Lecture seule, identifiée comme /edit (entry.py) ; on gère depuis la page d'un
projet ou d'un rôle (routes/manage.py)."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import threads, ui_equipe
from ..team import team
from .edit import HEADERS, Person, person_of, respond

router = APIRouter()


@router.get("/equipe", response_class=HTMLResponse)
def index(request: Request, person: Person = Depends(person_of)) -> HTMLResponse:
    with request.app.state.pool.connection() as conn:
        found, waiting = team(conn), threads.for_person(conn)
        starred = [threads.header(row) for row in threads.select(
            conn, "t.starred AND t.status = 'ouverte'", (), "t.assignee_key, t.queue, t.rank, t.id")]
        by = threads.starred_by(conn, [one["id"] for one in starred])
        projects = conn.execute("SELECT name, status FROM projects ORDER BY name").fetchall()
    return respond(ui_equipe.index(person, found, projects, waiting, [{**one, "starredBy": by[one["id"]]} for one in starred]))


@router.get("/etat")
def old_address() -> RedirectResponse:
    """L'ancienne page de l'état des rôles : l'équipe la remplace."""
    return RedirectResponse("/equipe", status_code=303, headers=HEADERS)
